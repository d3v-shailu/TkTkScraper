-- =============================================================================
-- ReelFlow  |  0001_schema  |  core tables, constraints, RLS
-- Target: Supabase (PostgreSQL 15+). Safe to run once on an empty project.
--
-- Security model
--   * Every user-owned row carries user_id; RLS restricts clients to their rows.
--   * Platform/AI secrets live in connections.secret_ciphertext (AES-256-GCM,
--     encrypted by the app). The column is NOT readable by anon/authenticated.
--   * Writes to secrets, queue and run tables go through the service role
--     (web API routes + worker). service_role bypasses RLS by design.
-- =============================================================================

-- ---------- enums -------------------------------------------------------------
create type public.platform          as enum ('youtube', 'instagram', 'facebook');
create type public.upload_status     as enum ('pending', 'uploading', 'uploaded', 'failed', 'skipped');
create type public.connection_kind   as enum ('apify', 'openrouter', 'nvidia', 'telegram', 'youtube', 'facebook', 'instagram');
create type public.connection_status as enum ('connected', 'error', 'expired', 'revoked');
create type public.queue_mode        as enum ('newest_first', 'oldest_first');
create type public.run_status        as enum ('running', 'succeeded', 'partial', 'failed');
create type public.run_mode          as enum ('initial', 'incremental');
create type public.log_level         as enum ('debug', 'info', 'warn', 'error');
create type public.ai_provider       as enum ('openrouter', 'nvidia');

-- ---------- helpers -----------------------------------------------------------
create function public.set_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

create function public.assert_valid_timezone() returns trigger
language plpgsql set search_path = '' as $$
begin
  if not exists (select 1 from pg_catalog.pg_timezone_names where name = new.timezone) then
    raise exception 'invalid timezone: %', new.timezone using errcode = '22023';
  end if;
  return new;
end $$;

create table public.app_meta (
  key   text primary key,
  value text not null
);
insert into public.app_meta (key, value) values ('schema_version', '1');

-- ---------- user_settings -----------------------------------------------------
create table public.user_settings (
  user_id                uuid primary key references auth.users (id) on delete cascade,
  ai_provider            public.ai_provider not null default 'openrouter',
  ai_primary_model       text,
  ai_fallback_model      text,
  ai_requests_per_minute integer not null default 20  check (ai_requests_per_minute between 1 and 600),
  apify_actor_id         text    not null default 'clockworks~tiktok-scraper' check (length(apify_actor_id) between 1 and 120),
  scrape_interval_hours  integer not null default 24  check (scrape_interval_hours between 1 and 168),
  timezone               text    not null default 'UTC',
  notify_on_success      boolean not null default true,
  notify_on_failure      boolean not null default true,
  notify_summary         boolean not null default true,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now()
);
create trigger user_settings_updated before update on public.user_settings
  for each row execute function public.set_updated_at();
create trigger user_settings_tz before insert or update of timezone on public.user_settings
  for each row execute function public.assert_valid_timezone();

-- Every new auth user gets a settings row automatically.
create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.user_settings (user_id) values (new.id) on conflict do nothing;
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------- accounts (a publishing destination / brand) -----------------------
create table public.accounts (
  id                uuid primary key default gen_random_uuid(),
  user_id           uuid not null references auth.users (id) on delete cascade,
  name              text not null check (length(btrim(name)) between 1 and 80),
  slug              text not null check (slug ~ '^[a-z0-9][a-z0-9-]{0,62}$'),
  timezone          text not null default 'UTC',
  region            text not null default 'india' check (region in ('india', 'usa')),
  videos_per_day    smallint not null default 1 check (videos_per_day between 1 and 6),
  posting_times     time[]   not null default '{}',
  enabled_platforms public.platform[] not null default '{youtube,instagram,facebook}'
                    check (cardinality(enabled_platforms) > 0),
  queue_mode        public.queue_mode not null default 'newest_first',
  max_attempts      smallint not null default 5 check (max_attempts between 1 and 20),
  paused            boolean  not null default false,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  unique (user_id, slug),
  unique (id, user_id)            -- target for composite FKs (cross-tenant safety)
);
create trigger accounts_updated before update on public.accounts
  for each row execute function public.set_updated_at();
create trigger accounts_tz before insert or update of timezone on public.accounts
  for each row execute function public.assert_valid_timezone();

-- ---------- connections (encrypted secrets) -----------------------------------
create table public.connections (
  id                uuid primary key default gen_random_uuid(),
  user_id           uuid not null references auth.users (id) on delete cascade,
  account_id        uuid,
  kind              public.connection_kind not null,
  label             text not null default 'default' check (length(btrim(label)) between 1 and 60),
  priority          smallint not null default 0,
  secret_ciphertext text not null check (secret_ciphertext like 'v1.%'),
  metadata          jsonb not null default '{}'::jsonb,   -- NON-secret info only (page id, channel title, chat id...)
  status            public.connection_status not null default 'connected',
  status_message    text,
  expires_at        timestamptz,
  last_checked_at   timestamptz,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  foreign key (account_id, user_id) references public.accounts (id, user_id) on delete cascade,
  -- publishing platforms belong to an account; apify / AI / telegram are account-wide
  constraint connections_scope check ((kind in ('youtube', 'facebook', 'instagram')) = (account_id is not null))
);
create unique index connections_unique
  on public.connections (user_id, kind, coalesce(account_id, '00000000-0000-0000-0000-000000000000'::uuid), label);
create index connections_lookup on public.connections (user_id, kind, status);
create trigger connections_updated before update on public.connections
  for each row execute function public.set_updated_at();

-- ---------- tiktok_profiles ---------------------------------------------------
create table public.tiktok_profiles (
  id                  uuid primary key default gen_random_uuid(),
  user_id             uuid not null references auth.users (id) on delete cascade,
  account_id          uuid not null,
  username            text not null check (username ~ '^[a-z0-9._]{1,64}$'),   -- lowercase, no leading @
  theme               text check (theme is null or length(theme) <= 60),
  video_limit         integer not null default 500 check (video_limit between 1 and 5000),
  active              boolean not null default true,
  initial_scraped     boolean not null default false,
  initial_scraped_at  timestamptz,
  last_scraped_at     timestamptz,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  foreign key (account_id, user_id) references public.accounts (id, user_id) on delete cascade,
  unique (user_id, username),
  unique (id, user_id)
);
create index tiktok_profiles_account on public.tiktok_profiles (account_id);
create trigger tiktok_profiles_updated before update on public.tiktok_profiles
  for each row execute function public.set_updated_at();

-- ---------- videos (the queue; replaces the Google Sheet rows) ----------------
create table public.videos (
  id                uuid primary key default gen_random_uuid(),
  user_id           uuid not null references auth.users (id) on delete cascade,
  account_id        uuid not null,
  tiktok_profile_id uuid,
  tiktok_video_id   text,
  video_url         text not null check (length(btrim(video_url)) > 0),
  title             text not null default '',
  description       text not null default '',
  queue_rank        bigint not null,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  foreign key (account_id, user_id) references public.accounts (id, user_id) on delete cascade,
  foreign key (tiktok_profile_id, user_id) references public.tiktok_profiles (id, user_id)
    on delete set null (tiktok_profile_id),
  unique (id, user_id),
  -- one URL per account (the old sheet de-duplication, now enforced by the DB)
  constraint videos_account_url_key unique (account_id, video_url),
  -- ranks are unique per account; deferred so rebalancing can renumber in one UPDATE
  constraint videos_rank_unique unique (account_id, queue_rank) deferrable initially deferred
);
create unique index videos_profile_tiktok_id_key
  on public.videos (tiktok_profile_id, tiktok_video_id) where tiktok_video_id is not null;
create index videos_queue on public.videos (account_id, queue_rank);
create trigger videos_updated before update on public.videos
  for each row execute function public.set_updated_at();

-- ---------- video_platform_status (replaces sheet columns D / E / F) ----------
create table public.video_platform_status (
  video_id     uuid not null,
  platform     public.platform not null,
  user_id      uuid not null,
  status       public.upload_status not null default 'pending',
  attempts     smallint not null default 0 check (attempts >= 0),
  last_error   text,
  external_id  text,
  external_url text,
  claimed_at   timestamptz,
  uploaded_at  timestamptz,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  primary key (video_id, platform),
  foreign key (video_id, user_id) references public.videos (id, user_id) on delete cascade
);
create index vps_work on public.video_platform_status (status) where status in ('pending', 'failed', 'uploading');
create index vps_uploaded_at on public.video_platform_status (user_id, uploaded_at) where uploaded_at is not null;
create trigger vps_updated before update on public.video_platform_status
  for each row execute function public.set_updated_at();

-- ---------- run history & logs ------------------------------------------------
create table public.scrape_runs (
  id                uuid primary key default gen_random_uuid(),
  user_id           uuid not null references auth.users (id) on delete cascade,
  tiktok_profile_id uuid not null,
  mode              public.run_mode not null,
  status            public.run_status not null default 'running',
  videos_found      integer not null default 0,
  videos_new        integer not null default 0,
  videos_failed     integer not null default 0,
  error             text,
  started_at        timestamptz not null default now(),
  finished_at       timestamptz,
  foreign key (tiktok_profile_id, user_id) references public.tiktok_profiles (id, user_id) on delete cascade
);
create index scrape_runs_recent on public.scrape_runs (user_id, started_at desc);

create table public.upload_runs (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users (id) on delete cascade,
  account_id  uuid not null,
  status      public.run_status not null default 'running',
  uploaded    integer not null default 0,
  failed      integer not null default 0,
  skipped     integer not null default 0,
  error       text,
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  foreign key (account_id, user_id) references public.accounts (id, user_id) on delete cascade
);
create index upload_runs_recent on public.upload_runs (user_id, started_at desc);

create table public.activity_logs (
  id         bigint generated always as identity primary key,
  user_id    uuid not null references auth.users (id) on delete cascade,
  account_id uuid,
  level      public.log_level not null default 'info',
  source     text not null check (source in ('scraper', 'uploader', 'ai', 'notifier', 'system', 'web')),
  message    text not null check (length(message) between 1 and 2000),
  context    jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index activity_logs_recent on public.activity_logs (user_id, created_at desc);

-- ---------- row level security ------------------------------------------------
alter table public.app_meta              enable row level security;   -- no policies: service role only
alter table public.user_settings         enable row level security;
alter table public.accounts              enable row level security;
alter table public.connections           enable row level security;
alter table public.tiktok_profiles       enable row level security;
alter table public.videos                enable row level security;
alter table public.video_platform_status enable row level security;
alter table public.scrape_runs           enable row level security;
alter table public.upload_runs           enable row level security;
alter table public.activity_logs         enable row level security;

create policy user_settings_select on public.user_settings for select to authenticated using (user_id = (select auth.uid()));
create policy user_settings_update on public.user_settings for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

create policy accounts_all on public.accounts for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy tiktok_profiles_all on public.tiktok_profiles for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

create policy connections_select on public.connections for select to authenticated using (user_id = (select auth.uid()));
create policy videos_select on public.videos for select to authenticated using (user_id = (select auth.uid()));
create policy videos_update on public.videos for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy videos_delete on public.videos for delete to authenticated using (user_id = (select auth.uid()));
create policy vps_select on public.video_platform_status for select to authenticated using (user_id = (select auth.uid()));
create policy scrape_runs_select on public.scrape_runs for select to authenticated using (user_id = (select auth.uid()));
create policy upload_runs_select on public.upload_runs for select to authenticated using (user_id = (select auth.uid()));
create policy activity_logs_select on public.activity_logs for select to authenticated using (user_id = (select auth.uid()));

-- ---------- grants (least privilege) ------------------------------------------
revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;

grant select, update on public.user_settings to authenticated;
grant select, insert, update, delete on public.accounts, public.tiktok_profiles to authenticated;
grant select on public.videos, public.video_platform_status,
                public.scrape_runs, public.upload_runs, public.activity_logs to authenticated;
grant update (title, description) on public.videos to authenticated;
grant delete on public.videos to authenticated;
-- connections: everything EXCEPT secret_ciphertext is readable; writes only via service role
grant select (id, user_id, account_id, kind, label, priority, metadata, status, status_message,
              expires_at, last_checked_at, created_at, updated_at)
  on public.connections to authenticated;
