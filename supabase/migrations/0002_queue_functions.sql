-- =============================================================================
-- ReelFlow  |  0002_queue_functions  |  queue ordering, claiming, scheduling
--
-- These functions are the database-side replacement for the old Google Sheets
-- logic ("insert after last fully-uploaded row", status columns D/E/F).
-- They are callable by the service role only (web API routes + worker).
-- =============================================================================

-- Minimum gap between uploads, fixed by videos_per_day (same table as the old README).
create function public.account_min_gap(p_videos_per_day smallint) returns interval
language sql immutable parallel safe set search_path = '' as $$
  select case p_videos_per_day
    when 1 then interval '24 hours'
    when 2 then interval '12 hours'
    when 3 then interval '8 hours'
    when 4 then interval '6 hours'
    else interval '4 hours'            -- 5 and 6 per day
  end
$$;

-- Where should a new video go?  Returns NULL when no integer gap is left (caller rebalances).
--   oldest_first : always append.
--   newest_first : legacy sheet behaviour. Insert right after the last fully-done video
--                  (every platform uploaded/skipped). If nothing is fully done yet, append.
create function public._compute_queue_rank(p_account_id uuid, p_mode public.queue_mode)
returns bigint language plpgsql set search_path = '' as $$
declare
  v_max  bigint;
  v_last bigint;
  v_next bigint;
begin
  select max(v.queue_rank) into v_max from public.videos v where v.account_id = p_account_id;
  if p_mode = 'oldest_first' or v_max is null then
    return coalesce(v_max, 0) + 1024;
  end if;

  select v.queue_rank into v_last
    from public.videos v
   where v.account_id = p_account_id
     and exists (select 1 from public.video_platform_status s where s.video_id = v.id)
     and not exists (select 1 from public.video_platform_status s
                      where s.video_id = v.id and s.status not in ('uploaded', 'skipped'))
   order by v.queue_rank desc
   limit 1;

  if v_last is null then
    return v_max + 1024;
  end if;

  select min(v.queue_rank) into v_next
    from public.videos v where v.account_id = p_account_id and v.queue_rank > v_last;
  if v_next is null then
    return v_last + 1024;
  end if;
  if v_next - v_last >= 2 then
    return v_last + (v_next - v_last) / 2;
  end if;
  return null;
end $$;

-- Renumber an account's queue with even gaps, preserving order.
create function public._rebalance_queue(p_account_id uuid) returns void
language sql set search_path = '' as $$
  update public.videos v
     set queue_rank = r.n * 1024
    from (select id, row_number() over (order by queue_rank, created_at, id) as n
            from public.videos where account_id = p_account_id) r
   where v.id = r.id
$$;

-- Add a scraped video to an account's queue. Idempotent and race-safe:
-- the account row is locked, so concurrent enqueues for one account are serialized.
create function public.enqueue_video(
  p_user_id           uuid,
  p_account_id        uuid,
  p_tiktok_profile_id uuid,
  p_tiktok_video_id   text,
  p_video_url         text,
  p_title             text,
  p_description       text
) returns table (video_id uuid, inserted boolean, queue_rank bigint)
language plpgsql set search_path = '' as $$
#variable_conflict use_column
declare
  v_acct public.accounts%rowtype;
  v_url  text := btrim(p_video_url);
  v_id   uuid;
  v_rank bigint;
begin
  if v_url is null or v_url = '' then
    raise exception 'video_url is required' using errcode = '22023';
  end if;

  select * into v_acct from public.accounts a
   where a.id = p_account_id and a.user_id = p_user_id
   for update;
  if not found then
    raise exception 'account not found' using errcode = 'P0002';
  end if;

  select v.id, v.queue_rank into v_id, v_rank
    from public.videos v
   where v.account_id = p_account_id
     and (v.video_url = v_url
          or (p_tiktok_video_id is not null and p_tiktok_profile_id is not null
              and v.tiktok_profile_id = p_tiktok_profile_id
              and v.tiktok_video_id = p_tiktok_video_id))
   limit 1;
  if found then
    return query select v_id, false, v_rank;
    return;
  end if;

  v_rank := public._compute_queue_rank(p_account_id, v_acct.queue_mode);
  if v_rank is null then
    perform public._rebalance_queue(p_account_id);
    v_rank := public._compute_queue_rank(p_account_id, v_acct.queue_mode);
  end if;

  insert into public.videos
    (user_id, account_id, tiktok_profile_id, tiktok_video_id, video_url, title, description, queue_rank)
  values
    (p_user_id, p_account_id, p_tiktok_profile_id, p_tiktok_video_id, v_url,
     coalesce(p_title, ''), coalesce(p_description, ''), v_rank)
  returning id into v_id;

  insert into public.video_platform_status (video_id, platform, user_id)
  select v_id, x.p, p_user_id
    from (select distinct unnest(v_acct.enabled_platforms) as p) x;

  return query select v_id, true, v_rank;
end $$;

-- Claim the first video (in queue order) that still needs work and flip its platform rows
-- to 'uploading'. Safe with several workers (FOR UPDATE SKIP LOCKED). Returns one row per
-- claimed platform, or nothing when the queue is empty.
create function public.claim_next_upload(p_account_id uuid, p_platforms public.platform[] default null)
returns table (
  video_id    uuid,
  platform    public.platform,
  video_url   text,
  title       text,
  description text,
  attempts    smallint,
  queue_rank  bigint
)
language plpgsql set search_path = '' as $$
#variable_conflict use_column
declare
  v_acct   public.accounts%rowtype;
  v_plats  public.platform[];
  v_target uuid;
begin
  select * into v_acct from public.accounts a where a.id = p_account_id;
  if not found then
    raise exception 'account not found' using errcode = 'P0002';
  end if;
  v_plats := coalesce(p_platforms, v_acct.enabled_platforms);

  select v.id into v_target
    from public.videos v
   where v.account_id = p_account_id
     and exists (select 1 from public.video_platform_status s
                  where s.video_id = v.id
                    and s.status in ('pending', 'failed')
                    and s.attempts < v_acct.max_attempts
                    and s.platform = any (v_plats))
   order by v.queue_rank
   limit 1
   for update of v skip locked;

  if v_target is null then
    return;
  end if;

  return query
  with claimed as (
    update public.video_platform_status s
       set status = 'uploading', claimed_at = now(), attempts = s.attempts + 1, last_error = null
     where s.video_id = v_target
       and s.status in ('pending', 'failed')
       and s.attempts < v_acct.max_attempts
       and s.platform = any (v_plats)
    returning s.video_id, s.platform, s.attempts
  )
  select c.video_id, c.platform, v.video_url, v.title, v.description, c.attempts, v.queue_rank
    from claimed c
    join public.videos v on v.id = c.video_id
   order by c.platform;
end $$;

-- Record the outcome for one platform. An 'uploaded' row is never downgraded.
-- Returns true when a row changed.
create function public.mark_upload_result(
  p_video_id     uuid,
  p_platform     public.platform,
  p_status       public.upload_status,
  p_external_id  text default null,
  p_external_url text default null,
  p_error        text default null
) returns boolean
language plpgsql set search_path = '' as $$
declare
  v_rows integer;
begin
  if p_status not in ('uploaded', 'failed', 'skipped', 'pending') then
    raise exception 'invalid result status: %', p_status using errcode = '22023';
  end if;

  update public.video_platform_status s
     set status       = p_status,
         external_id  = case when p_status = 'uploaded' then coalesce(p_external_id, s.external_id)  else s.external_id  end,
         external_url = case when p_status = 'uploaded' then coalesce(p_external_url, s.external_url) else s.external_url end,
         last_error   = case when p_status = 'failed'   then left(coalesce(p_error, 'unknown error'), 2000)
                             when p_status = 'uploaded' then null
                             else s.last_error end,
         uploaded_at  = case when p_status = 'uploaded' then coalesce(s.uploaded_at, now()) else s.uploaded_at end,
         claimed_at   = null
   where s.video_id = p_video_id
     and s.platform = p_platform
     and (s.status <> 'uploaded' or p_status = 'uploaded');

  get diagnostics v_rows = row_count;
  return v_rows > 0;
end $$;

-- Recover claims left behind by a crashed worker.
create function public.reset_stale_uploads(p_older_than interval default interval '30 minutes')
returns integer language plpgsql set search_path = '' as $$
declare
  v_rows integer;
begin
  update public.video_platform_status s
     set status     = case when s.attempts >= a.max_attempts then 'failed'::public.upload_status
                           else 'pending'::public.upload_status end,
         last_error = 'claim expired (worker stopped before finishing)',
         claimed_at = null
    from public.videos v
    join public.accounts a on a.id = v.account_id
   where s.video_id = v.id
     and s.status = 'uploading'
     and s.claimed_at < now() - p_older_than;
  get diagnostics v_rows = row_count;
  return v_rows;
end $$;

-- Dashboard "retry" button: failed -> pending with a fresh attempt budget.
create function public.retry_failed_uploads(p_account_id uuid, p_video_id uuid default null)
returns integer language plpgsql set search_path = '' as $$
declare
  v_rows integer;
begin
  update public.video_platform_status s
     set status = 'pending', attempts = 0, last_error = null, claimed_at = null
    from public.videos v
   where s.video_id = v.id
     and v.account_id = p_account_id
     and s.status = 'failed'
     and (p_video_id is null or v.id = p_video_id);
  get diagnostics v_rows = row_count;
  return v_rows;
end $$;

-- Scheduling gate: daily cap (videos_per_day per local day) + minimum gap between uploads.
create function public.account_upload_window(p_account_id uuid, p_now timestamptz default now())
returns table (uploads_today integer, last_uploaded_at timestamptz, next_allowed_at timestamptz, can_upload boolean)
language plpgsql stable set search_path = '' as $$
#variable_conflict use_column
declare
  v_acct      public.accounts%rowtype;
  v_day_start timestamptz;
  v_today     integer;
  v_last      timestamptz;
  v_next      timestamptz;
begin
  select * into v_acct from public.accounts a where a.id = p_account_id;
  if not found then
    raise exception 'account not found' using errcode = 'P0002';
  end if;

  v_day_start := date_trunc('day', p_now at time zone v_acct.timezone) at time zone v_acct.timezone;

  select count(distinct s.video_id)::integer into v_today
    from public.video_platform_status s
    join public.videos v on v.id = s.video_id
   where v.account_id = p_account_id
     and s.uploaded_at >= v_day_start and s.uploaded_at <= p_now;

  select max(s.uploaded_at) into v_last
    from public.video_platform_status s
    join public.videos v on v.id = s.video_id
   where v.account_id = p_account_id and s.uploaded_at <= p_now;

  v_next := case when v_last is null then null
                 else v_last + public.account_min_gap(v_acct.videos_per_day) end;

  return query select
    v_today, v_last, v_next,
    (not v_acct.paused)
      and v_today < v_acct.videos_per_day
      and (v_next is null or p_now >= v_next);
end $$;

create function public.prune_activity_logs(p_keep_days integer default 30) returns integer
language plpgsql set search_path = '' as $$
declare
  v_rows integer;
begin
  delete from public.activity_logs where created_at < now() - make_interval(days => p_keep_days);
  get diagnostics v_rows = row_count;
  return v_rows;
end $$;

-- Sheet-like view for the dashboard: one row per video with youtube / instagram / facebook columns.
create view public.queue_view with (security_invoker = true) as
select v.id, v.user_id, v.account_id, v.tiktok_profile_id, v.video_url, v.title, v.description,
       v.queue_rank, v.created_at,
       (array_agg(s.status) filter (where s.platform = 'youtube'))[1]   as youtube,
       (array_agg(s.status) filter (where s.platform = 'instagram'))[1] as instagram,
       (array_agg(s.status) filter (where s.platform = 'facebook'))[1]  as facebook,
       coalesce(bool_and(s.status in ('uploaded', 'skipped')), false)   as fully_done
  from public.videos v
  left join public.video_platform_status s on s.video_id = v.id
 group by v.id;

grant select on public.queue_view to authenticated;

-- ---------- function privileges: service role only ----------------------------
revoke all on all functions in schema public from public, anon, authenticated;
grant execute on function
  public.enqueue_video(uuid, uuid, uuid, text, text, text, text),
  public.claim_next_upload(uuid, public.platform[]),
  public.mark_upload_result(uuid, public.platform, public.upload_status, text, text, text),
  public.reset_stale_uploads(interval),
  public.retry_failed_uploads(uuid, uuid),
  public.account_upload_window(uuid, timestamptz),
  public.prune_activity_logs(integer),
  public.account_min_gap(smallint)
to service_role;

update public.app_meta set value = '2' where key = 'schema_version';
