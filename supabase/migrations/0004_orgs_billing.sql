-- =============================================================================
-- ReelFlow  |  0004_orgs_billing  |  organizations, teams, plans & billing
--
-- Data model: an organization is the billing + team unit. Domain rows keep
-- their existing `user_id` (now meaning "the org owner this data belongs to"),
-- so the worker pipeline is unchanged. Team members gain access through
-- `memberships`: RLS grants a user every row whose owner shares an org with
-- them. Every user automatically owns a personal org (trigger + backfill).
--
-- Plans: seeded `plans` rows hold the limits. New orgs start on `pro` with a
-- 30-day trial; when the trial lapses without a Stripe subscription the
-- effective plan falls back to `free`. Stripe state lives on the org row.
-- =============================================================================

-- ---------- organizations & memberships --------------------------------------
create table public.organizations (
  id                    uuid primary key default gen_random_uuid(),
  name                  text not null check (length(btrim(name)) between 1 and 80),
  slug                  text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{0,62}$'),
  owner_user_id         uuid not null references auth.users (id) on delete cascade,
  plan                  text not null default 'pro' check (plan in ('free', 'pro', 'business')),
  subscription_status   text not null default 'trialing'
                        check (subscription_status in ('trialing', 'active', 'past_due', 'canceled')),
  trial_ends_at         timestamptz not null default now() + interval '30 days',
  stripe_customer_id    text,
  stripe_subscription_id text,
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now()
);
create trigger organizations_updated before update on public.organizations
  for each row execute function public.set_updated_at();
create index organizations_owner on public.organizations (owner_user_id);

create table public.memberships (
  id         uuid primary key default gen_random_uuid(),
  org_id     uuid not null references public.organizations (id) on delete cascade,
  user_id    uuid not null references auth.users (id) on delete cascade,
  role       text not null default 'member' check (role in ('owner', 'admin', 'member')),
  email      text not null default '' check (email ~ '^[^@]+@[^@]+\.[^@]+$' or email = ''),
  created_at timestamptz not null default now(),
  unique (org_id, user_id),
  unique (org_id, email)
);
create index memberships_user on public.memberships (user_id);

-- ---------- plans (seeded limits) ---------------------------------------------
create table public.plans (
  id                  text primary key check (id in ('free', 'pro', 'business')),
  name                text not null,
  max_accounts        integer not null check (max_accounts between 1 and 1000),
  max_profiles        integer not null check (max_profiles between 1 and 10000),
  max_videos_per_day  integer not null check (max_videos_per_day between 1 and 6),
  price_monthly_cents integer not null check (price_monthly_cents >= 0)
);

insert into public.plans (id, name, max_accounts, max_profiles, max_videos_per_day, price_monthly_cents) values
  ('free',     'Free',     1,  2,  2,     0),
  ('pro',      'Pro',      3,  10, 6,  1900),
  ('business', 'Business', 10, 40, 6,  4900);

-- ---------- access helpers (security definer: no RLS recursion) ---------------
create function public.is_org_member(p_org_id uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.memberships
    where org_id = p_org_id and user_id = (select auth.uid())
  )
$$;

create function public.can_access_user(p_user_id uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  -- the row owner themself, or anyone sharing an organization with the owner
  select p_user_id = (select auth.uid())
    or exists (
      select 1
      from public.memberships a
      join public.memberships b on b.org_id = a.org_id
      where a.user_id = (select auth.uid()) and b.user_id = p_user_id
    )
$$;

-- ---------- new users get settings + a personal organization ------------------
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  v_org uuid;
  v_base text;
begin
  insert into public.user_settings (user_id) values (new.id) on conflict do nothing;
  v_base := lower(regexp_replace(coalesce(nullif(split_part(new.email, '@', 1), ''), 'workspace'),
                                 '[^a-z0-9]+', '-', 'g'));
  v_base := regexp_replace(v_base, '^-+|-+$', '', 'g');
  if v_base = '' or v_base is null then v_base := 'workspace'; end if;
  insert into public.organizations (name, slug, owner_user_id)
  values (
    left(coalesce(nullif(split_part(new.email, '@', 1), ''), 'workspace'), 60) || '''s workspace',
    left(v_base, 48) || '-' || substr(replace(new.id::text, '-', ''), 1, 8),
    new.id
  )
  on conflict (slug) do nothing
  returning id into v_org;
  if v_org is null then
    select id into v_org from public.organizations where owner_user_id = new.id limit 1;
  end if;
  insert into public.memberships (org_id, user_id, role, email)
  values (v_org, new.id, 'owner', coalesce(new.email, ''))
  on conflict do nothing;
  return new;
end $$;

-- Backfill: one personal organization for every pre-existing user.
do $$
declare
  u record;
  v_org uuid;
  v_base text;
  v_attempt int;
begin
  for u in select id, email from auth.users loop
    if exists (select 1 from public.memberships where user_id = u.id) then
      continue;
    end if;
    v_base := lower(regexp_replace(coalesce(nullif(split_part(u.email, '@', 1), ''), 'workspace'),
                                   '[^a-z0-9]+', '-', 'g'));
    v_base := regexp_replace(v_base, '^-+|-+$', '', 'g');
    if v_base = '' or v_base is null then v_base := 'workspace'; end if;
    v_attempt := 0;
    loop
      begin
        insert into public.organizations (name, slug, owner_user_id)
        values (
          left(coalesce(nullif(split_part(u.email, '@', 1), ''), 'workspace'), 60) || '''s workspace',
          left(v_base, 44) || '-' || substr(replace(u.id::text, '-', ''), 1, 8)
                             || case when v_attempt > 0 then '-' || v_attempt::text else '' end,
          u.id
        )
        returning id into v_org;
        exit;
      exception when unique_violation then
        v_attempt := v_attempt + 1;
        if v_attempt > 5 then raise; end if;
      end;
    end loop;
    insert into public.memberships (org_id, user_id, role, email)
    values (v_org, u.id, 'owner', coalesce(u.email, ''));
  end loop;
end $$;

-- ---------- billing helpers ----------------------------------------------------
create function public.effective_plan_for_user(p_user_id uuid) returns text
language sql stable security definer set search_path = '' as $$
  -- Pro/Business while the subscription is live or the trial still runs; free afterwards.
  select case
    when o.plan <> 'free' and o.subscription_status in ('active', 'past_due') then o.plan
    when o.plan <> 'free' and o.subscription_status = 'trialing'
         and o.trial_ends_at is not null and o.trial_ends_at > now() then o.plan
    else 'free'
  end
  from public.organizations o
  where o.owner_user_id = p_user_id
  order by o.created_at
  limit 1
$$;

create function public.plan_limits_for_user(p_user_id uuid)
returns table (plan text, max_accounts integer, max_profiles integer, max_videos_per_day integer)
language sql stable security definer set search_path = '' as $$
  with org as (
    select o.plan, o.subscription_status, o.trial_ends_at
    from public.organizations o
    where o.owner_user_id = p_user_id
    order by o.created_at
    limit 1
  ),
  effective as (
    select case
      when org.plan <> 'free' and org.subscription_status in ('active', 'past_due') then org.plan
      when org.plan <> 'free' and org.subscription_status = 'trialing'
           and org.trial_ends_at is not null and org.trial_ends_at > now() then org.plan
      else 'free'
    end as plan
    from org
  )
  select e.plan, pl.max_accounts, pl.max_profiles, pl.max_videos_per_day
  from effective e
  join public.plans pl on pl.id = e.plan
$$;

-- Usage snapshot for the billing page (no counters to maintain: derived live).
create view public.org_usage with (security_invoker = true) as
select
  o.id                                                as org_id,
  o.owner_user_id,
  (select count(*) from public.accounts a
     where a.user_id = o.owner_user_id)               as accounts,
  (select count(*) from public.tiktok_profiles p
     where p.user_id = o.owner_user_id)               as profiles,
  (select count(*) from public.video_platform_status s
     join public.videos v on v.id = s.video_id
     where v.user_id = o.owner_user_id
       and s.status = 'uploaded'
       and s.uploaded_at >= date_trunc('month', now())) as uploads_this_month
from public.organizations o;

-- ---------- RLS ----------------------------------------------------------------
alter table public.organizations enable row level security;
alter table public.memberships   enable row level security;
alter table public.plans         enable row level security;

create policy organizations_select on public.organizations for select to authenticated
  using (public.is_org_member(id));
create policy organizations_update on public.organizations for update to authenticated
  using (owner_user_id = (select auth.uid()))
  with check (owner_user_id = (select auth.uid()));
create policy memberships_select on public.memberships for select to authenticated
  using (public.is_org_member(org_id) or user_id = (select auth.uid()));

-- plans are public reference data for signed-in users
create policy plans_select on public.plans for select to authenticated using (true);

-- domain rows: readable/writable by the owner and by org members
drop policy accounts_all on public.accounts;
create policy accounts_all on public.accounts for all to authenticated
  using (public.can_access_user(user_id)) with check (public.can_access_user(user_id));
drop policy tiktok_profiles_all on public.tiktok_profiles;
create policy tiktok_profiles_all on public.tiktok_profiles for all to authenticated
  using (public.can_access_user(user_id)) with check (public.can_access_user(user_id));

drop policy connections_select on public.connections;
create policy connections_select on public.connections for select to authenticated
  using (public.can_access_user(user_id));
drop policy videos_select on public.videos;
create policy videos_select on public.videos for select to authenticated
  using (public.can_access_user(user_id));
drop policy videos_update on public.videos;
create policy videos_update on public.videos for update to authenticated
  using (public.can_access_user(user_id)) with check (public.can_access_user(user_id));
drop policy videos_delete on public.videos;
create policy videos_delete on public.videos for delete to authenticated
  using (public.can_access_user(user_id));
drop policy vps_select on public.video_platform_status;
create policy vps_select on public.video_platform_status for select to authenticated
  using (public.can_access_user(user_id));
drop policy scrape_runs_select on public.scrape_runs;
create policy scrape_runs_select on public.scrape_runs for select to authenticated
  using (public.can_access_user(user_id));
drop policy upload_runs_select on public.upload_runs;
create policy upload_runs_select on public.upload_runs for select to authenticated
  using (public.can_access_user(user_id));
drop policy activity_logs_select on public.activity_logs;
create policy activity_logs_select on public.activity_logs for select to authenticated
  using (public.can_access_user(user_id));

-- ---------- grants (least privilege) -------------------------------------------
revoke all on public.organizations, public.memberships, public.plans from anon, authenticated;
grant select on public.organizations, public.memberships to authenticated;
grant select on public.plans to authenticated;
grant execute on function
  public.effective_plan_for_user(uuid),
  public.plan_limits_for_user(uuid),
  public.is_org_member(uuid),
  public.can_access_user(uuid)
to authenticated, service_role;

update public.app_meta set value = '4' where key = 'schema_version';
