-- Street problem reports: a problem at a spot on a street (broken curb ramp, blocked sidewalk, dead pushbutton).
-- Design: docs/street_reports.md, decision D-134. Run this whole file once in the Supabase SQL editor; it is safe to run again.
-- Separate from problem_reports (which is about places), so the working place-report form is not touched.
-- No name, account or IP address is stored. Photos are JPEGs re-encoded in the browser (no camera or GPS data).

create table if not exists public.street_reports (
  id              uuid primary key,                                   -- chosen by the browser: a retry cannot create a duplicate
  created_at      timestamptz not null default now(),
  region          text not null check (region ~ '^[a-z0-9_]{1,40}$'),
  category        text not null check (category in (                  -- the City of Cincinnati 311 categories
                    'curb_ramps', 'sidewalk_repair', 'sidewalk_obstructions', 'audible_signal', 'handrails',
                    'public_wall', 'water_ponding', 'signal_timing', 'traffic_signal', 'accessible_parking_sign',
                    'street_sign', 'streetcar', 'accessibility_complaint', 'reasonable_accommodation',
                    'trash_cart_exemption', 'trash_cart_pickup')),
  severity        text not null default 'hard' check (severity in ('blocked', 'hard', 'annoying')),
  lat             double precision not null check (lat between -90 and 90),
  lon             double precision not null check (lon between -180 and 180),
  node_id         integer check (node_id is null or node_id >= 0),    -- the walking-network node the pin snapped to
  graph_id        text check (graph_id is null or char_length(graph_id) <= 40),   -- which graph build node_id belongs to
  street_label    text check (char_length(street_label) <= 200),      -- "6th St at Vine St", as the person saw it
  location_source text not null default 'tapped' check (location_source in ('gps', 'tapped', 'typed')),
  accuracy_m      integer check (accuracy_m is null or accuracy_m between 0 and 100000),
  observed_at     timestamptz not null default now(),
  note            text check (char_length(note) <= 1000),
  photo_count     smallint not null default 0 check (photo_count between 0 and 3),
  device_id       uuid not null,                                      -- random id kept in the visitor's browser, for rate limits
  page_url        text check (char_length(page_url) <= 300),
  user_agent      text check (char_length(user_agent) <= 300),
  -- the accessibility team's side
  status          text not null default 'new'
                    check (status in ('new', 'in_review', 'needs_info', 'fixed', 'wont_fix', 'duplicate')),
  team_notes      text,
  trust           real,                                               -- set by rules later; never by the browser
  expires_at      timestamptz not null default (now() + interval '60 days'),
  updated_at      timestamptz not null default now()
);
create index if not exists street_reports_created_idx on public.street_reports (created_at desc);
create index if not exists street_reports_region_idx on public.street_reports (region, created_at desc);
create index if not exists street_reports_device_idx on public.street_reports (device_id, created_at);

create table if not exists public.street_report_photos (
  report_id uuid not null references public.street_reports (id) on delete cascade,
  position  smallint not null check (position between 1 and 3),
  photo     bytea not null check (octet_length(photo) <= 250000 and substring(photo from 1 for 3) = '\xffd8ff'::bytea),
  primary key (report_id, position)
);

-- A street report shows on the map in full as soon as it is saved, with no checking step (D-137, owner 2026-12-07).
-- The team can hide the note and photos of one report by setting this to false; its sign stays until the status changes.
alter table public.street_reports add column if not exists is_public boolean not null default true;
alter table public.street_reports alter column is_public set default true;

-- "Is this still a problem?" (D-144): what visitors answered about a report.
--   confirmed_at   the last "Yes"; it also keeps the report 60 more days
--   closed_at      when a "No" took it off the map (status becomes 'fixed'); null when the team closed it, or nobody did
--   status_before  the status it had then, so an Undo puts it back
--   closed_with    the report the "No" was about: older reports of the same kind at the same spot close with it
alter table public.street_reports add column if not exists confirmed_at timestamptz;
alter table public.street_reports add column if not exists closed_at timestamptz;
alter table public.street_reports add column if not exists status_before text;
alter table public.street_reports add column if not exists closed_with uuid;

-- One answer per browser per report; a new answer replaces the old one. No name, account, position or IP address.
create table if not exists public.street_report_answers (
  report_id  uuid not null references public.street_reports (id) on delete cascade,
  device_id  uuid not null,                                            -- the same random browser id reports use
  answer     text not null check (answer in ('still_there', 'gone')),
  created_at timestamptz not null default now(),
  primary key (report_id, device_id)
);
create index if not exists street_report_answers_device_idx on public.street_report_answers (device_id, created_at);
create index if not exists street_report_answers_created_idx on public.street_report_answers (created_at);
alter table public.street_report_answers enable row level security;
revoke all on public.street_report_answers from anon, authenticated;

alter table public.street_reports enable row level security;
alter table public.street_report_photos enable row level security;
revoke all on public.street_reports from anon, authenticated;
revoke all on public.street_report_photos from anon, authenticated;

-- Put the photos of one call into street_report_photos after the ones that are already there. Returns how many it added.
create or replace function public._street_add_photos(p_report_id uuid, p_photos text[]) returns int
language plpgsql security definer set search_path = public as $$
declare
  have int;
  b64 text;
  v bytea;
  added int := 0;
begin
  if p_photos is null then return 0; end if;
  select count(*) into have from street_report_photos where report_id = p_report_id;
  foreach b64 in array p_photos loop
    continue when b64 is null or b64 = '';
    if have + added >= 3 then raise exception 'At most 3 photos per report.'; end if;
    if char_length(b64) > 340000 then raise exception 'The photo is too large.'; end if;
    v := decode(b64, 'base64');
    if octet_length(v) > 250000 or substring(v from 1 for 3) <> '\xffd8ff'::bytea then
      raise exception 'The photo must be a JPEG of at most 250 KB.';
    end if;
    added := added + 1;
    insert into street_report_photos (report_id, position, photo) values (p_report_id, have + added, v);
  end loop;
  update street_reports set photo_count = have + added, updated_at = now() where id = p_report_id;
  return added;
end $$;
revoke all on function public._street_add_photos from public, anon, authenticated;

create or replace function public.submit_street_report(
  p_report_id uuid, p_device_id uuid, p_category text, p_severity text,
  p_lat double precision, p_lon double precision, p_region text,
  p_street_label text default null, p_location_source text default 'tapped', p_accuracy_m integer default null,
  p_note text default null, p_photos_b64 text[] default null,
  p_node_id integer default null, p_graph_id text default null,
  p_page_url text default null, p_user_agent text default null,
  p_website text default null                                          -- hidden "honeypot" field: real people leave it empty
) returns text
language plpgsql security definer set search_path = public as $$
begin
  if coalesce(p_website, '') <> '' then
    return upper(substr(p_report_id::text, 1, 8));                     -- looks like a robot: pretend it worked, store nothing
  end if;
  if exists (select 1 from street_reports where id = p_report_id) then
    return upper(substr(p_report_id::text, 1, 8));                     -- a retry of a saved report: no new row, no rate check
  end if;
  if p_region not in ('cincinnati', 'oxford') then
    raise exception 'Street reports are not open for this city yet.';
  end if;
  perform pg_advisory_xact_lock(7002);                                 -- one writer at a time, so the limits below cannot race
  if (select count(*) from street_reports where created_at > now() - interval '1 hour') >= 200 then
    raise exception 'The report form is very busy right now; please try again in an hour.';
  end if;
  if (select count(*) from street_reports
        where device_id = p_device_id and created_at > now() - interval '1 day') >= 10 then
    raise exception 'Too many reports from this device today; please try again tomorrow.';
  end if;
  insert into street_reports (id, region, category, severity, lat, lon, node_id, graph_id, street_label,
                              location_source, accuracy_m, note, device_id, page_url, user_agent)
  values (p_report_id, p_region, p_category, coalesce(nullif(p_severity, ''), 'hard'), round(p_lat::numeric, 6), round(p_lon::numeric, 6),
          p_node_id, left(p_graph_id, 40), left(nullif(trim(p_street_label), ''), 200),
          coalesce(nullif(p_location_source, ''), 'tapped'), p_accuracy_m, left(nullif(trim(p_note), ''), 1000),
          p_device_id, left(p_page_url, 300), left(p_user_agent, 300))
  on conflict (id) do nothing;
  perform public._street_add_photos(p_report_id, p_photos_b64);
  return upper(substr(p_report_id::text, 1, 8));                       -- the reference code shown to the visitor
end $$;
revoke all on function public.submit_street_report from public;
grant execute on function public.submit_street_report to anon, authenticated;

-- Details after the tap: only the device that sent the report, only within 24 hours.
create or replace function public.add_street_details(
  p_report_id uuid, p_device_id uuid, p_severity text default null, p_note text default null,
  p_photos_b64 text[] default null
) returns boolean
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  update street_reports
     set severity = coalesce(nullif(p_severity, ''), severity),
         note = coalesce(left(nullif(trim(p_note), ''), 1000), note),
         updated_at = now()
   where id = p_report_id and device_id = p_device_id and created_at > now() - interval '24 hours';
  get diagnostics n = row_count;
  if n = 0 then return false; end if;
  perform public._street_add_photos(p_report_id, p_photos_b64);
  return true;
end $$;
revoke all on function public.add_street_details from public;
grant execute on function public.add_street_details to anon, authenticated;

-- Delete my report: the browser that sent it knows both ids.
create or replace function public.delete_street_report(p_report_id uuid, p_device_id uuid) returns boolean
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  delete from street_reports where id = p_report_id and device_id = p_device_id;
  get diagnostics n = row_count;
  return n > 0;
end $$;
revoke all on function public.delete_street_report from public;
grant execute on function public.delete_street_report to anon, authenticated;

-- The street problems everyone may see on the map and in route steps of one city (D-137): open ones that have not expired,
-- newest first, each one from the moment it is saved. Where it is, what kind, how bad, when it was seen, the note and the
-- number of photos (unless the team switched is_public off for that report); a note is left out only when it holds a web
-- address, email address or phone number (nobody reads notes first, so those are kept back by rule). The device and the page address never leave the table. The team hides a report by
-- setting its status to fixed, wont_fix or duplicate.
-- Requests for a personal service (an accommodation, trash cart help) are not street conditions and are never listed.
-- The page asks once for the whole city, so the database is not told where a visitor looks or walks.
-- confirmed_at is the last time a visitor answered "Yes" to "Is this still a problem?" (D-144, further down); null until then.
-- The list gained that column on 2026-12-08, and a function's result cannot be changed in place: it is dropped and made
-- again in one transaction, so the page never finds it missing.
begin;
drop function if exists public.street_reports_open(text);
create or replace function public.street_reports_open(p_region text)
returns table (ref text, category text, severity text, lat double precision, lon double precision, street_label text,
               observed_at timestamptz, note text, photo_count smallint, confirmed_at timestamptz)
language sql stable security definer set search_path = public as $$
  select upper(substr(r.id::text, 1, 8)), r.category, r.severity, r.lat, r.lon, r.street_label, r.observed_at,
         case when r.is_public
               and r.note !~* '(https?://|www\.|[a-z0-9._%+-]+@[a-z0-9-]+\.[a-z]{2,}|[0-9][0-9 ().-]{7,}[0-9])'
              then left(r.note, 600) end,
         case when r.is_public then r.photo_count else 0::smallint end,
         r.confirmed_at
    from street_reports r
   where r.region = p_region
     and r.status not in ('fixed', 'wont_fix', 'duplicate')
     and r.expires_at > now()
     and r.category not in ('reasonable_accommodation', 'trash_cart_exemption', 'trash_cart_pickup')
   order by r.observed_at desc
   limit 1000
$$;
revoke all on function public.street_reports_open from public;
grant execute on function public.street_reports_open to anon, authenticated;
commit;

-- One public photo of a street report, as base64 JPEG (null when there is none or the report is not public).
create or replace function public.street_report_photo(p_ref text, p_position int) returns text
language sql stable security definer set search_path = public as $$
  select encode(p.photo, 'base64')
    from street_reports r join street_report_photos p on p.report_id = r.id
   where upper(substr(r.id::text, 1, 8)) = upper(p_ref)
     and p.position = p_position
     and r.is_public
     and r.status not in ('fixed', 'wont_fix', 'duplicate')
     and r.expires_at > now()
   order by r.created_at desc
   limit 1
$$;
revoke all on function public.street_report_photo from public;
grant execute on function public.street_report_photo to anon, authenticated;

-- "Is this still a problem?" (D-144). The map asks it on the problem card and when a visitor is at the spot.
--   'still_there'  the report stays, shows "still there <when>" and is kept 60 more days
--   'gone'         the report leaves the map and the routes at once: its status becomes 'fixed'. The row and its photos stay
--                  in the table (hidden from everyone but the team), so a wrong tap can be undone and the record of how
--                  long the problem lasted is kept; purge_old_street_reports deletes it after 24 months like every report.
--   'undo'         takes back this browser's "gone" of the last 30 minutes; the report returns if that answer closed it
-- Returns 'open' (the report is on the map), 'closed' (it is not) or 'missing' (no such report in this city).
-- How many "gone" answers close a report is the one number below (v_need). It is 1: the owner wants a removed barrier off
-- the map at once, as reports show at once (D-137). Only answers given after the last "Yes" count.
-- The map shows only the latest report of a kind at a spot (D-138), so "gone" is about the spot: earlier open reports of
-- the same kind within 10 m close with it, or the older one would come back in its place. Undo reopens them together.
-- The answer carries the report's code and the browser's random id, never a position.
create or replace function public.answer_street_report(p_ref text, p_region text, p_device_id uuid, p_answer text)
returns text
language plpgsql security definer set search_path = public as $$
declare
  v_need constant int := 1;
  r street_reports%rowtype;
  v_open boolean;
  v_gone int;
  n int;
begin
  if p_answer is null or p_answer not in ('still_there', 'gone', 'undo') then
    raise exception 'Unknown answer.';
  end if;
  if p_device_id is null then raise exception 'Unknown answer.'; end if;
  perform pg_advisory_xact_lock(7003);                                 -- one writer at a time, so the limits and the count cannot race
  select * into r from street_reports
   where upper(substr(id::text, 1, 8)) = upper(p_ref) and region = p_region
   order by created_at desc limit 1;
  if not found then return 'missing'; end if;
  v_open := r.status not in ('fixed', 'wont_fix', 'duplicate') and r.expires_at > now();

  if p_answer = 'undo' then
    delete from street_report_answers
     where report_id = r.id and device_id = p_device_id and answer = 'gone' and created_at > now() - interval '30 minutes';
    get diagnostics n = row_count;
    if n > 0 and r.closed_at is not null and r.status = 'fixed' then   -- closed by visitors, not by the team
      select count(*) into v_gone from street_report_answers
       where report_id = r.id and answer = 'gone' and created_at > coalesce(r.confirmed_at, '-infinity');
      if v_gone < v_need then
        update street_reports
           set status = coalesce(status_before, 'new'), closed_at = null, status_before = null, closed_with = null, updated_at = now()
         where (id = r.id or closed_with = r.id) and status = 'fixed' and closed_at is not null;
        return 'open';
      end if;
    end if;
    return case when v_open then 'open' else 'closed' end;
  end if;

  if not v_open then return 'closed'; end if;                          -- already off the map: nothing to add
  if (select count(*) from street_report_answers where created_at > now() - interval '1 hour') >= 1000 then
    raise exception 'Very busy right now; please try again in an hour.';
  end if;
  if (select count(*) from street_report_answers
       where device_id = p_device_id and created_at > now() - interval '1 day') >= 40 then
    raise exception 'Too many answers from this device today; please try again tomorrow.';
  end if;
  insert into street_report_answers (report_id, device_id, answer) values (r.id, p_device_id, p_answer)
  on conflict (report_id, device_id) do update set answer = excluded.answer, created_at = now();

  if p_answer = 'still_there' then
    update street_reports
       set confirmed_at = now(), expires_at = greatest(expires_at, now() + interval '60 days'), updated_at = now()
     where id = r.id;
    return 'open';
  end if;
  select count(*) into v_gone from street_report_answers
   where report_id = r.id and answer = 'gone' and created_at > coalesce(r.confirmed_at, '-infinity');
  if v_gone >= v_need then
    update street_reports s
       set status_before = s.status, status = 'fixed', closed_at = now(), closed_with = r.id, updated_at = now()
     where s.id = r.id
        or (s.region = r.region and s.category = r.category and s.observed_at <= r.observed_at
            and s.status not in ('fixed', 'wont_fix', 'duplicate')
            and sqrt(power((s.lat - r.lat) * 111320, 2) + power((s.lon - r.lon) * 111320 * cos(radians(r.lat)), 2)) <= 10);
    return 'closed';
  end if;
  return 'open';
end $$;
revoke all on function public.answer_street_report from public;
grant execute on function public.answer_street_report to anon, authenticated;

-- The page asks this before showing the button, so nobody sees a form that cannot save.
create or replace function public.street_ping() returns text
language sql stable as $$ select 'ok'::text $$;
revoke all on function public.street_ping from public;
grant execute on function public.street_ping to anon, authenticated;

-- Retention: 24 months, like place reports. Run now and then, or schedule it with pg_cron.
create or replace function public.purge_old_street_reports(p_months int default 24) returns int
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  delete from street_reports where created_at < now() - make_interval(months => p_months);
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.purge_old_street_reports from public, anon, authenticated;

-- For the accessibility team (Dashboard -> Table Editor -> street_reports_review). Photos are not in this view.
create or replace view public.street_reports_review as
select
  upper(substr(id::text, 1, 8)) as ref,
  created_at, status, category, severity, street_label, region, lat, lon, note, photo_count,
  location_source, accuracy_m, expires_at, team_notes, id, is_public,
  confirmed_at, closed_at,                                             -- visitors' "still there" and "gone" (D-144)
  (select count(*) from public.street_report_answers a where a.report_id = street_reports.id and a.answer = 'still_there') as said_still_there,
  (select count(*) from public.street_report_answers a where a.report_id = street_reports.id and a.answer = 'gone') as said_gone
from public.street_reports
order by created_at desc;
revoke all on public.street_reports_review from anon, authenticated;
