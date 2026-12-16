-- "Feedback" for the Accessibility Map: a visitor says what is not working in the app, or sends an idea, and can
-- attach one photo or screenshot.
--
-- Run once in the Supabase SQL editor (Dashboard -> SQL -> New query -> paste -> Run).
-- Safe to re-run: every statement is idempotent.
-- The map shows the Feedback button to everybody while the open code 'everyone' is switched on here, and to a browser
-- that opened a partner link while that partner's code is switched on (it checks feedback_ping). Before this script has
-- been run nobody sees the button.
-- To close feedback for the public again (partner links keep working):
--   update public.partner_links set active = false where code = 'everyone';
--
-- Design (same pattern as problem_reports.sql)
--   * partner_links         one row per organization that tests the app: its link code and an on/off switch.
--                           NOT readable or writable from the browser. Add and switch rows in the dashboard.
--   * app_feedback          raw rows. NOT readable or writable from the browser.
--   * feedback_ping         true when a link code exists and is switched on. The page asks before it shows the button.
--   * submit_app_feedback   the only way the public page can write: checks the code, validates everything, rate-limits
--                           per device, ignores robots (hidden field), and is safe to retry (same id = same row).
--   * app_feedback_status   the status and the team's short reply of the feedback one device sent. The browser that
--                           sent it knows both ids, nobody else does.
--   * delete_app_feedback   delete my feedback, with the same proof.
--   * app_feedback_review   a view for the team in the Supabase dashboard (no photo bytes, so it is fast).
-- The photo is resized and stripped of location data in the tester's browser, then stored in the row (JPEG, at most
-- 250 KB). No name, account, position or IP address is stored. Feedback is never shown on the map.
--
-- To add a partner (pick your own code: 3 to 40 lower-case letters, digits or dashes; make it hard to guess):
--   insert into public.partner_links (code, name) values ('cin-7f3k', 'Cincinnati partner');
-- Their link is then  https://zenaism.github.io/accessibility-map/data/map/cincinnati.html?partner=cin-7f3k
-- To switch a link off:  update public.partner_links set active = false where code = 'cin-7f3k';

create table if not exists public.partner_links (
  code        text primary key check (code ~ '^[a-z0-9][a-z0-9-]{2,39}$'),
  name        text not null check (char_length(name) between 1 and 120),   -- who the link is for (an organization, not a person)
  active      boolean not null default true,                               -- off: the button hides and nothing new is accepted
  note        text,
  created_at  timestamptz not null default now()
);
alter table public.partner_links enable row level security;
revoke all on public.partner_links from anon, authenticated;
-- Feedback from every visitor goes under this code (D-157). Not inserted again once it exists, so a switch-off stays.
insert into public.partner_links (code, name, note)
values ('everyone', 'Everyone', 'Open feedback: every visitor of the map sees the Feedback button while this row is active')
on conflict (code) do nothing;

create table if not exists public.app_feedback (
  id          uuid primary key,                                  -- chosen by the browser: a retry cannot create a duplicate
  created_at  timestamptz not null default now(),
  partner     text not null references public.partner_links (code),
  kind        text check (kind is null or kind in ('problem', 'idea')),    -- optional on the form
  body        text not null check (char_length(body) between 5 and 500),
  photo       bytea check (photo is null or (octet_length(photo) <= 400000
                and substring(photo from 1 for 3) = '\xffd8ff'::bytea)),   -- a JPEG, at most 400 KB
  device_id   uuid not null,                                     -- random id kept in the tester's browser, for rate limits
  region      text check (region is null or region ~ '^[a-z0-9_]{1,40}$'),  -- the city the map was showing
  view        text check (view is null or view ~ '^[a-z0-9_-]{1,40}$'),     -- what the page was showing (start, results, place...)
  page_url    text check (char_length(page_url) <= 300),
  user_agent  text check (char_length(user_agent) <= 300),
  -- the team's side: edit these in the dashboard. The tester sees the status as a word (Sent, Working on it, Fixed)
  -- and the reply as one line under it.
  status      text not null default 'new' check (status in ('new', 'doing', 'done')),
  team_reply  text check (char_length(team_reply) <= 200),
  team_notes  text,
  updated_at  timestamptz not null default now()
);
-- Three states only. A table made by the first version of this script allowed five: narrow it (safe to run again).
alter table public.app_feedback drop constraint if exists app_feedback_status_check;
update public.app_feedback set status = 'new' where status not in ('new', 'doing', 'done');
alter table public.app_feedback add constraint app_feedback_status_check check (status in ('new', 'doing', 'done'));
create index if not exists app_feedback_created_idx on public.app_feedback (created_at desc);
create index if not exists app_feedback_device_idx on public.app_feedback (device_id, created_at);
create index if not exists app_feedback_partner_idx on public.app_feedback (partner, created_at desc);

alter table public.app_feedback enable row level security;
revoke all on public.app_feedback from anon, authenticated;

-- The page asks this before showing the button: is this link code switched on? A wrong code and a switched-off code
-- look the same from outside.
create or replace function public.feedback_ping(p_partner text) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from partner_links where code = lower(trim(p_partner)) and active)
$$;
revoke all on function public.feedback_ping from public;
grant execute on function public.feedback_ping to anon, authenticated;

create or replace function public.submit_app_feedback(
  p_id uuid, p_device_id uuid, p_partner text, p_body text,
  p_kind text default null, p_photo_b64 text default null,
  p_region text default null, p_view text default null,
  p_page_url text default null, p_user_agent text default null,
  p_website text default null                                    -- hidden "honeypot" field: real people leave it empty
) returns text
language plpgsql security definer set search_path = public as $$
declare
  v_photo bytea := null;
  v_code  text := lower(trim(coalesce(p_partner, '')));
begin
  if coalesce(p_website, '') <> '' then
    return upper(substr(p_id::text, 1, 8));                      -- looks like a robot: pretend it worked, store nothing
  end if;
  if exists (select 1 from app_feedback where id = p_id) then
    return upper(substr(p_id::text, 1, 8));                      -- a retry of saved feedback: no new row, no rate check
  end if;
  if not exists (select 1 from partner_links where code = v_code and active) then
    raise exception 'This feedback link is switched off.';
  end if;
  perform pg_advisory_xact_lock(7004);                           -- one writer at a time, so the limits below cannot race
  -- the device id is chosen by the browser, so a script can invent new ones: the global cap is what protects the free database
  if (select count(*) from app_feedback where created_at > now() - interval '1 hour') >= 200 then
    raise exception 'The feedback form is very busy right now; please try again in an hour.';
  end if;
  if (select count(*) from app_feedback
        where device_id = p_device_id and created_at > now() - interval '1 day') >= 10 then
    raise exception 'Too many from this device today; please try again tomorrow.';
  end if;
  if p_photo_b64 is not null and p_photo_b64 <> '' then
    if char_length(p_photo_b64) > 340000 then
      raise exception 'The photo is too large.';
    end if;
    v_photo := decode(p_photo_b64, 'base64');
    if octet_length(v_photo) > 250000 or substring(v_photo from 1 for 3) <> '\xffd8ff'::bytea then
      raise exception 'The photo must be a JPEG of at most 250 KB.';
    end if;
  end if;
  insert into app_feedback (id, partner, kind, body, photo, device_id, region, view, page_url, user_agent)
  values (p_id, v_code, nullif(trim(p_kind), ''), trim(p_body), v_photo, p_device_id,
          -- the city and the view only help the team read the feedback: odd characters are dropped, never a reason to refuse it
          nullif(left(regexp_replace(lower(coalesce(p_region, '')), '[^a-z0-9_]', '', 'g'), 40), ''),
          nullif(left(regexp_replace(lower(coalesce(p_view, '')), '[^a-z0-9_-]', '', 'g'), 40), ''),
          left(p_page_url, 300), left(p_user_agent, 300))
  on conflict (id) do nothing;                                   -- a retry of the same feedback is not stored twice
  return upper(substr(p_id::text, 1, 8));                        -- the reference code shown to the tester
end $$;
revoke all on function public.submit_app_feedback from public;
grant execute on function public.submit_app_feedback to anon, authenticated;

-- The status of my feedback: the browser that sent it knows the device id and the ids, nobody else does.
create or replace function public.app_feedback_status(p_device_id uuid, p_ids uuid[])
returns table (id uuid, status text, team_reply text, updated_at timestamptz)
language sql stable security definer set search_path = public as $$
  select f.id, f.status, f.team_reply, f.updated_at
    from app_feedback f
   where f.device_id = p_device_id and f.id = any (p_ids[1:50])
$$;
revoke all on function public.app_feedback_status from public;
grant execute on function public.app_feedback_status to anon, authenticated;

-- Delete my feedback (the text and the photo go with the row).
create or replace function public.delete_app_feedback(p_id uuid, p_device_id uuid) returns boolean
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  delete from app_feedback where id = p_id and device_id = p_device_id;
  get diagnostics n = row_count;
  return n > 0;
end $$;
revoke all on function public.delete_app_feedback from public;
grant execute on function public.delete_app_feedback to anon, authenticated;

-- Retention: feedback is kept for 24 months. Run now and then (SQL editor), or schedule it with pg_cron.
create or replace function public.purge_old_app_feedback(p_months int default 24) returns int
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  delete from app_feedback where created_at < now() - make_interval(months => p_months);
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.purge_old_app_feedback from public, anon, authenticated;

-- updated_at follows every change the team makes in the dashboard, so the backup and the tester's list see it.
create or replace function public.app_feedback_touch() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end $$;
drop trigger if exists app_feedback_touch on public.app_feedback;
create trigger app_feedback_touch before update on public.app_feedback
  for each row execute function public.app_feedback_touch();

-- For the team (Dashboard -> Table Editor -> app_feedback_review). Photos are not in this view.
create or replace view public.app_feedback_review as
select
  upper(substr(f.id::text, 1, 8)) as ref,
  f.created_at, f.status, f.kind, p.name as partner_name, f.partner, f.body,
  (f.photo is not null) as has_photo, f.region, f.view, f.team_reply, f.team_notes, f.page_url, f.user_agent, f.id
from public.app_feedback f
join public.partner_links p on p.code = f.partner
order by f.created_at desc;
revoke all on public.app_feedback_review from anon, authenticated;
