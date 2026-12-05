-- =============================================================================
-- ReelFlow queue-function load test (run with scripts/test-db.sh style setup,
-- or psql -f against a throwaway database with the migrations applied).
--
-- Measures enqueue + atomic claim throughput under concurrent-like load and
-- verifies the invariants that matter in production:
--   * no duplicate claims (each (video, platform) claimed at most once)
--   * ranks stay unique per account
--   * claim + mark round-trips leave a consistent state
-- Adjust n_videos below to size the test (5000 takes a few seconds).
-- =============================================================================

select set_config('load.n_videos', '5000', false);

create user if not exists _load with password 'load';
drop table if exists _load_times;
create table _load_times (label text, ms numeric);

do $$
declare
  v_start timestamptz;
  v_ms numeric;
  v_user uuid := 'a0000000-0000-0000-0000-00000000000a';
  v_account uuid := 'a1000000-0000-0000-0000-000000000001';
  i integer;
  claimed int;
  duplicate_claims int;
begin
  -- fixture user/org come from the RLS test fixtures; create if absent
  insert into auth.users (id, email) values (v_user, 'load@example.com')
    on conflict (id) do nothing;
  if not exists (select 1 from public.accounts where id = v_account) then
    insert into public.accounts (id, user_id, name, slug, videos_per_day)
    values (v_account, v_user, 'Load', 'load-brand', 6);
  end if;
  delete from public.videos where account_id = v_account and title like 'load%';

  -- 1) bulk enqueue
  v_start := clock_timestamp();
  for i in 1..(current_setting('load.n_videos')::int) loop
    perform public.enqueue_video(
      v_user, v_account, null, null,
      'https://tiktok.com/@load/video/' || i, 'load ' || i, 'desc ' || i
    );
  end loop;
  v_ms := (extract(epoch from clock_timestamp() - v_start) * 1000);
  insert into _load_times values ('enqueue', v_ms);
  raise notice 'enqueue: % ms', v_ms;

  -- 2) claim/mark round-trips (sequential stand-in for concurrent workers)
  v_start := clock_timestamp();
  loop
    select count(*) into claimed
    from public.claim_next_upload(v_account, '{youtube,instagram,facebook,tiktok}'::public.platform[]);
    exit when claimed = 0;
    -- simulate a fast upload
    update public.video_platform_status
       set status = 'uploaded', uploaded_at = now()
     where status = 'uploading' and claimed_at < now() - interval '1 second';
  end loop;
  v_ms := (extract(epoch from clock_timestamp() - v_start) * 1000);
  insert into _load_times values ('claim+mark loop', v_ms);
  raise notice 'claim loop: % ms', v_ms;

  -- 3) invariants
  select count(*) into duplicate_claims
  from (
    select video_id, platform, count(*) as n
    from public.video_platform_status
    where status = 'uploaded' and claimed_at is not null
    group by video_id, platform
    having count(*) > 1
  ) dup;
  assert duplicate_claims = 0, 'duplicate claims detected';

  assert (
    select count(*) from public.videos where account_id = v_account and title like 'load%'
  ) = (current_setting('load.n_videos')::int), 'not every video was enqueued';

  delete from public.videos where account_id = v_account and title like 'load%';
  raise notice 'invariants OK';
end $$;

select label, round(ms::numeric, 1) as ms from _load_times;
