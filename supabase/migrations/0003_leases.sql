-- =============================================================================
-- ReelFlow  |  0003_leases  |  cross-worker mutual exclusion for cycles
--
-- Postgres advisory locks are bound to a database session, and the worker
-- talks to Supabase over stateless REST, so a "lease" is a row with an expiry:
-- the first worker to refresh an expired lease owns it. The scrape cycle takes
-- the "scrape_cycle" lease so several worker containers never scrape the same
-- profile at the same time (uploads were already safe via atomic claims).
--
-- Safe to run once on a project already at schema version 2.
-- =============================================================================

create table public.worker_leases (
  name        text primary key check (length(btrim(name)) between 1 and 80),
  owner       text not null check (length(btrim(owner)) between 1 and 120),
  acquired_at timestamptz not null default now(),
  expires_at  timestamptz not null
);

-- Service role only: no RLS policies on purpose, like app_meta.
alter table public.worker_leases enable row level security;

create function public.acquire_lease(p_name text, p_owner text, p_seconds integer default 600)
returns boolean
language plpgsql volatile set search_path = '' as $$
begin
  insert into public.worker_leases (name, owner, expires_at)
  values (p_name, p_owner, now() + make_interval(secs => greatest(coalesce(p_seconds, 600), 5)))
  on conflict (name) do update
    set owner       = excluded.owner,
        acquired_at = now(),
        expires_at  = excluded.expires_at
    where public.worker_leases.expires_at <= now();   -- only steal expired leases
  return found;
end $$;

create function public.release_lease(p_name text, p_owner text)
returns void
language sql volatile set search_path = '' as $$
  delete from public.worker_leases where name = p_name and owner = p_owner;
$$;

-- ---------- privileges: service role only --------------------------------------
revoke all on public.worker_leases from anon, authenticated;
revoke all on all functions in schema public from public, anon, authenticated;
grant execute on function
  public.acquire_lease(text, text, integer),
  public.release_lease(text, text)
to service_role;

update public.app_meta set value = '3' where key = 'schema_version';
