-- "How was the route?" answers, asked once a walker arrives (five faces, sad to happy).
--
-- Run once in the Supabase SQL editor (Dashboard -> SQL -> New query -> paste -> Run).
-- Safe to re-run: every statement is idempotent.
--
-- Design (same pattern as ratings.sql)
--   * route_feedback         raw rows, one per arrival. NOT readable from the browser.
--   * submit_route_feedback  the only way the public page can write: validates, rate-limits, and lets a
--                            device change its own answer for the same arrival (upsert on feedback_id).
-- No IP address, name, account or position is stored. device_id is the random id kept in the visitor's
-- browser. The route's length is stored, its coordinates are not.

create table if not exists public.route_feedback (
  id           bigint generated always as identity primary key,
  feedback_id  uuid        not null unique,                 -- made in the browser, one per arrival
  device_id    uuid        not null,
  region       text        not null check (region ~ '^[a-z0-9-]{1,40}$'),
  link_id      text        not null check (link_id ~ '^[a-z0-9-]{1,140}$'),  -- the destination place
  score        smallint    not null check (score between 1 and 5),  -- 1 awful, 2 bad, 3 okay, 4 good, 5 great
  route_source text                 check (route_source in ('graph', 'saved')),
  route_feet   integer              check (route_feet between 0 and 200000),
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);
create index if not exists route_feedback_link_idx on public.route_feedback (link_id);
create index if not exists route_feedback_device_time_idx on public.route_feedback (device_id, updated_at);

alter table public.route_feedback enable row level security;
revoke all on public.route_feedback from anon, authenticated;

create or replace function public.submit_route_feedback(
  p_feedback_id uuid, p_device_id uuid, p_region text, p_link_id text, p_score int,
  p_route_source text default null, p_route_feet int default null
) returns void
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from route_feedback
        where device_id = p_device_id and updated_at > now() - interval '1 day') >= 60 then
    raise exception 'Too many answers from this device today; please try again tomorrow.';
  end if;
  insert into route_feedback (feedback_id, device_id, region, link_id, score, route_source, route_feet)
  values (p_feedback_id, p_device_id, p_region, p_link_id, p_score, p_route_source, p_route_feet)
  on conflict (feedback_id) do update set
    score = excluded.score, updated_at = now()
    where route_feedback.device_id = excluded.device_id;   -- only the device that made it can change it
end $$;
revoke all on function public.submit_route_feedback from public;
grant execute on function public.submit_route_feedback to anon, authenticated;
