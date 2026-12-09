-- Team dashboard for the Accessibility Map: the people who build the map read what was sent (app feedback, and the
-- problems visitors reported on places and streets), set a feedback status, take a report off the public map, and export.
-- Run this once in the Supabase SQL editor, after app_feedback.sql, problem_reports.sql and street_reports.sql.
-- It is safe to run again.
--
-- Who gets in: a team link per device. A link carries a long random key; only its SHA-256 is stored here, so nobody who
-- reads this table can rebuild a link. Each device can be switched off on its own. The tables stay closed to the browser:
-- every function below checks the key first and answers nothing without it.
--
--   Add a device (run in the SQL editor; the answer is the key, shown this once):
--     select public.team_add_device('Lab laptop');
--   The link for that device is   <site>/data/map/dashboard.html#team=<the key>
--   See the devices:     select name, active, created_at, last_seen from public.team_devices order by created_at;
--   Switch one off:      update public.team_devices set active = false where name = 'Lab laptop';
--
-- Functions the page calls (all take the key first):
--   * team_ping              is this key switched on?
--   * team_feedback_list     every app feedback, without the photo
--   * team_reports_list      every place report and street report, in one shape, with whether it is on the public map
--   * team_photo             one photo, base64
--   * team_feedback_update   status (new, doing, done), the reply the tester sees, the team note
--   * team_report_update     take a report off the public map or put it back, and the team note

create table if not exists public.team_devices (
  key_hash   text primary key check (key_hash ~ '^[0-9a-f]{64}$'),   -- sha256 of the key; the key itself is never stored
  name       text not null check (char_length(name) between 1 and 80),
  active     boolean not null default true,
  created_at timestamptz not null default now(),
  last_seen  timestamptz
);
alter table public.team_devices enable row level security;
revoke all on public.team_devices from anon, authenticated;

-- A new device: makes the key, stores its hash, answers the key once. Only the project owner can run it.
create or replace function public.team_add_device(p_name text) returns text
language plpgsql security definer set search_path = public as $$
declare
  v_key text := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
begin
  insert into team_devices (key_hash, name) values (encode(sha256(convert_to(v_key, 'UTF8')), 'hex'), trim(p_name));
  return v_key;
end $$;
revoke all on function public.team_add_device from public, anon, authenticated;

-- Is this a key of a device that is switched on? Also notes when the device was last seen (at most every 5 minutes).
create or replace function public._team_ok(p_key text) returns boolean
language plpgsql security definer set search_path = public as $$
declare
  v_hash text;
begin
  if p_key is null or p_key !~ '^[0-9a-f]{64}$' then return false; end if;
  v_hash := encode(sha256(convert_to(p_key, 'UTF8')), 'hex');
  update team_devices d set last_seen = now()
   where d.key_hash = v_hash and d.active and (d.last_seen is null or d.last_seen < now() - interval '5 minutes');
  return exists (select 1 from team_devices d where d.key_hash = v_hash and d.active);
end $$;
revoke all on function public._team_ok from public, anon, authenticated;

create or replace function public.team_ping(p_key text) returns boolean
language sql security definer set search_path = public as $$
  select public._team_ok(p_key);
$$;
revoke all on function public.team_ping from public;
grant execute on function public.team_ping to anon, authenticated;

create or replace function public.team_feedback_list(p_key text)
returns table (id uuid, ref text, created_at timestamptz, kind text, body text, region text, view text, page_url text,
               user_agent text, status text, team_reply text, team_notes text, photo_count int, updated_at timestamptz)
language plpgsql security definer set search_path = public as $$
#variable_conflict use_column
begin
  if not _team_ok(p_key) then raise exception 'This team link is switched off.'; end if;
  return query
    select f.id, upper(substr(f.id::text, 1, 8)), f.created_at, f.kind, f.body, f.region, f.view, f.page_url,
           f.user_agent, f.status, f.team_reply, f.team_notes, (f.photo is not null)::int, f.updated_at
      from app_feedback f
     order by f.created_at desc
     limit 5000;
end $$;
revoke all on function public.team_feedback_list from public;
grant execute on function public.team_feedback_list to anon, authenticated;

-- Place reports and street reports in one shape. severity is low, moderate or high for both (a street report stores
-- annoying, hard, blocked). on_map follows the same rules as place_reports and street_reports_open; taken_off says the
-- team took it off (a report can also be off the map because it is old, or because it is not a kind the map shows).
create or replace function public.team_reports_list(p_key text)
returns table (id uuid, kind text, ref text, created_at timestamptz, region text, category text, severity text, body text,
               location text, lat double precision, lon double precision, link_id text, on_map boolean,
               taken_off boolean, photo_count int, team_notes text, expires_at timestamptz, updated_at timestamptz)
language plpgsql security definer set search_path = public as $$
#variable_conflict use_column
begin
  if not _team_ok(p_key) then raise exception 'This team link is switched off.'; end if;
  return query
    select x.id, x.kind, upper(substr(x.id::text, 1, 8)), x.created_at, x.region, x.category, x.severity, x.body,
           x.location, x.lat, x.lon, x.link_id, x.on_map, x.taken_off, x.photo_count, x.team_notes, x.expires_at,
           x.updated_at
      from (
        select r.id, 'place'::text as kind, r.created_at, r.region, r.category, r.severity, r.description as body,
               r.place_name as location, null::double precision as lat, null::double precision as lon, r.link_id,
               (r.status not in ('fixed', 'wont_fix', 'duplicate') and r.link_id is not null
                 and r.created_at > now() - interval '180 days') as on_map,
               r.status in ('fixed', 'wont_fix', 'duplicate') as taken_off,
               (r.photo is not null)::int as photo_count, r.team_notes,
               (r.created_at + interval '180 days') as expires_at, r.updated_at
          from problem_reports r
        union all
        select s.id, 'street'::text, s.created_at, s.region, s.category,
               case s.severity when 'blocked' then 'high' when 'hard' then 'moderate' else 'low' end,
               s.note, s.street_label, s.lat, s.lon, null::text,
               (s.status not in ('fixed', 'wont_fix', 'duplicate') and s.expires_at > now()
                 and s.category not in ('reasonable_accommodation', 'trash_cart_exemption', 'trash_cart_pickup')),
               s.status in ('fixed', 'wont_fix', 'duplicate'),
               s.photo_count::int, s.team_notes, s.expires_at, s.updated_at
          from street_reports s
      ) x
     order by x.created_at desc
     limit 5000;
end $$;
revoke all on function public.team_reports_list from public;
grant execute on function public.team_reports_list to anon, authenticated;

-- One photo, base64. p_kind is feedback, place or street; p_position is 1 to 3 and only matters for a street report.
create or replace function public.team_photo(p_key text, p_kind text, p_id uuid, p_position int default 1) returns text
language plpgsql security definer set search_path = public as $$
declare
  v_photo bytea;
begin
  if not _team_ok(p_key) then raise exception 'This team link is switched off.'; end if;
  if p_kind = 'feedback' then
    select f.photo into v_photo from app_feedback f where f.id = p_id;
  elsif p_kind = 'place' then
    select r.photo into v_photo from problem_reports r where r.id = p_id;
  elsif p_kind = 'street' then
    select p.photo into v_photo from street_report_photos p where p.report_id = p_id and p.position = coalesce(p_position, 1);
  else
    raise exception 'Unknown kind.';
  end if;
  return encode(v_photo, 'base64');
end $$;
revoke all on function public.team_photo from public;
grant execute on function public.team_photo to anon, authenticated;

create or replace function public.team_feedback_update(p_key text, p_id uuid, p_status text, p_reply text default null,
                                                       p_notes text default null) returns boolean
language plpgsql security definer set search_path = public as $$
begin
  if not _team_ok(p_key) then raise exception 'This team link is switched off.'; end if;
  if p_status is null or p_status not in ('new', 'doing', 'done') then raise exception 'Unknown status.'; end if;
  update app_feedback f
     set status = p_status, team_reply = nullif(left(trim(coalesce(p_reply, '')), 200), ''),
         team_notes = nullif(left(trim(coalesce(p_notes, '')), 2000), '')
   where f.id = p_id;
  return found;
end $$;
revoke all on function public.team_feedback_update from public;
grant execute on function public.team_feedback_update to anon, authenticated;

-- Off the map = status fixed (the map hides fixed, wont_fix and duplicate). Back on the map = status new, unless the
-- report already has a status the map shows.
create or replace function public.team_report_update(p_key text, p_kind text, p_id uuid, p_on_map boolean,
                                                     p_notes text default null) returns boolean
language plpgsql security definer set search_path = public as $$
declare
  v_notes text := nullif(left(trim(coalesce(p_notes, '')), 2000), '');
begin
  if not _team_ok(p_key) then raise exception 'This team link is switched off.'; end if;
  if p_on_map is null then raise exception 'Say whether the report is on the map.'; end if;
  if p_kind = 'place' then
    update problem_reports r
       set status = case when not p_on_map then 'fixed'
                         when r.status in ('fixed', 'wont_fix', 'duplicate') then 'new' else r.status end,
           team_notes = v_notes, updated_at = now()
     where r.id = p_id;
  elsif p_kind = 'street' then
    update street_reports s
       set status = case when not p_on_map then 'fixed'
                         when s.status in ('fixed', 'wont_fix', 'duplicate') then 'new' else s.status end,
           team_notes = v_notes, updated_at = now()
     where s.id = p_id;
  else
    raise exception 'Unknown kind.';
  end if;
  return found;
end $$;
revoke all on function public.team_report_update from public;
grant execute on function public.team_report_update to anon, authenticated;
