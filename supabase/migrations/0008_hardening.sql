-- =============================================================================
-- ReelFlow  |  0008_hardening  |  worker heartbeat, public status, audit log
--
-- * worker_status: one-row heartbeat written by every worker cycle pass; the
--   dashboard and the public status page use it as a dead-man switch.
-- * public_status(): anon-callable RPC for a status page — only exposes the
--   heartbeat age and schema version, never row data.
-- * audit_log: immutable trail of sensitive actions (connections, team,
--   billing, deletions). Service role writes; owner/org members read.
-- =============================================================================

create table public.worker_status (
  id           boolean primary key default true check (id),
  heartbeat_at timestamptz not null default now(),
  version      text not null default ''
);
alter table public.worker_status enable row level security;  -- service role only

create function public.public_status()
returns table (worker_seen_seconds integer, schema_version text)
language sql stable security definer set search_path = '' as $$
  select
    coalesce(
      extract(epoch from (now() - (select heartbeat_at from public.worker_status where id)))::integer,
      null
    ),
    (select value from public.app_meta where key = 'schema_version')
$$;

create table public.audit_log (
  id         bigint generated always as identity primary key,
  user_id    uuid not null references auth.users (id) on delete cascade,
  action     text not null check (length(btrim(action)) between 1 and 80),
  target     text not null default '' check (length(target) <= 200),
  detail     jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index audit_log_recent on public.audit_log (user_id, created_at desc);

alter table public.audit_log enable row level security;
create policy audit_log_select on public.audit_log for select to authenticated
  using (public.can_access_user(user_id));

-- ---------- grants --------------------------------------------------------------
revoke all on public.worker_status, public.audit_log from anon, authenticated;
grant select on public.audit_log to authenticated;
grant execute on function public.public_status() to anon, authenticated, service_role;

update public.app_meta set value = '7' where key = 'schema_version';
