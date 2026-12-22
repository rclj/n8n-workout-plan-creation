-- 002 · Claiming an event so it is processed once, but can be retried if it failed
-- Fixes a gap in the workflow: today a request is marked as seen BEFORE it is
-- processed, so a request that fails halfway can never be sent again.

create table public.processed_events (
  event_key  text primary key,
  workflow   text not null,
  status     text not null default 'processing'
             check (status in ('processing', 'done', 'failed')),
  attempts   int not null default 1,
  updated_at timestamptz not null default now()
);

-- true  = go ahead (new event, or the earlier attempt failed)
-- false = stop (already done, or being processed right now)
-- One statement, so two simultaneous requests cannot both get true.
create function public.claim_event (p_event_key text, p_workflow text)
returns boolean
language sql
set search_path = public
as $$
  with claimed as (
    insert into public.processed_events as e (event_key, workflow)
    values (p_event_key, p_workflow)
    on conflict (event_key) do update
      set status = 'processing', attempts = e.attempts + 1, updated_at = now()
      where e.status = 'failed'
    returning 1
  )
  select exists (select 1 from claimed);
$$;

create function public.finish_event (p_event_key text, p_ok boolean)
returns void
language sql
set search_path = public
as $$
  update public.processed_events
  set status = case when p_ok then 'done' else 'failed' end, updated_at = now()
  where event_key = p_event_key;
$$;

alter table public.processed_events enable row level security;
revoke all on public.processed_events from anon, authenticated;
grant select, insert, update, delete on public.processed_events to service_role;
revoke execute on function public.claim_event, public.finish_event from public, anon, authenticated;
grant execute on function public.claim_event, public.finish_event to service_role;
