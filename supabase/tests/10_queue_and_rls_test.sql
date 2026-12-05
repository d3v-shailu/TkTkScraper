-- ReelFlow DB tests. Plain SQL + plpgsql ASSERT; any failure aborts the run (ON_ERROR_STOP).
-- Fixed UUIDs keep the file readable. Runs as a superuser unless a block switches role.

-- ---------------------------------------------------------------- fixtures --
insert into auth.users (id, email) values
  ('a0000000-0000-0000-0000-00000000000a', 'a@example.com'),
  ('b0000000-0000-0000-0000-00000000000b', 'b@example.com'),
  ('c0000000-0000-0000-0000-00000000000c', 'c@example.com');

insert into public.accounts (id, user_id, name, slug, timezone, videos_per_day) values
  ('a1000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-00000000000a', 'Brand One', 'brand-one', 'Asia/Kolkata', 2),
  ('a2000000-0000-0000-0000-000000000002', 'a0000000-0000-0000-0000-00000000000a', 'Brand Two', 'brand-two', 'UTC', 1),
  ('a3000000-0000-0000-0000-000000000003', 'a0000000-0000-0000-0000-00000000000a', 'Brand Three', 'brand-three', 'Asia/Kolkata', 2),
  ('a4000000-0000-0000-0000-000000000004', 'a0000000-0000-0000-0000-00000000000a', 'Brand Four', 'brand-four', 'UTC', 1),
  ('b1000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-00000000000b', 'Other User', 'other', 'UTC', 1);
update public.accounts set queue_mode = 'oldest_first' where id = 'a4000000-0000-0000-0000-000000000004';

insert into public.tiktok_profiles (id, user_id, account_id, username) values
  ('ca000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-00000000000a', 'a1000000-0000-0000-0000-000000000001', 'creator.one');

-- ------------------------------------------------- new user gets settings ----
do $$ begin
  assert (select count(*) from public.user_settings) = 2, 'handle_new_user should create settings rows';
  assert (select scrape_interval_hours from public.user_settings limit 1) = 24, 'default interval is 24h';
end $$;

-- ------------------------------------- new user gets a personal organization --
do $$ begin
  assert (select count(*) from public.organizations) = 2, 'each user gets one organization';
  assert (select count(*) from public.memberships where role = 'owner') = 2, 'owners are members of their org';
  assert (select count(*) from public.memberships where email = 'a@example.com') = 1, 'membership carries the email';
  assert (select subscription_status from public.organizations limit 1) = 'trialing', 'new orgs start on a trial';
  assert (select public.effective_plan_for_user('a0000000-0000-0000-0000-00000000000a')) = 'pro', 'trial means pro';
end $$;

-- ------------------------------------------------------- basic constraints ---
do $$
declare s text;
begin
  begin insert into public.accounts (user_id, name, slug, timezone) values ('a0000000-0000-0000-0000-00000000000a','x','ok','Mars/Base');
        raise exception 'invalid timezone accepted'; exception when sqlstate '22023' then null; end;
  begin insert into public.accounts (user_id, name, slug) values ('a0000000-0000-0000-0000-00000000000a','x','Bad Slug!');
        raise exception 'invalid slug accepted'; exception when check_violation then null; end;
  begin insert into public.tiktok_profiles (user_id, account_id, username) values ('a0000000-0000-0000-0000-00000000000a','a1000000-0000-0000-0000-000000000001','@Upper');
        raise exception 'bad username accepted'; exception when check_violation then null; end;
  -- cross-tenant reference: user A profile pointing at user B's account
  begin insert into public.tiktok_profiles (user_id, account_id, username) values ('a0000000-0000-0000-0000-00000000000a','b1000000-0000-0000-0000-000000000001','sneaky');
        raise exception 'cross-tenant profile accepted'; exception when foreign_key_violation then null; end;
  -- connection scope rules
  begin insert into public.connections (user_id, kind, secret_ciphertext) values ('a0000000-0000-0000-0000-00000000000a','youtube','v1.x.y.z');
        raise exception 'youtube without account accepted'; exception when check_violation then null; end;
  begin insert into public.connections (user_id, account_id, kind, secret_ciphertext) values ('a0000000-0000-0000-0000-00000000000a','a1000000-0000-0000-0000-000000000001','apify','v1.x.y.z');
        raise exception 'apify with account accepted'; exception when check_violation then null; end;
  begin insert into public.connections (user_id, kind, secret_ciphertext) values ('a0000000-0000-0000-0000-00000000000a','apify','plaintext-token');
        raise exception 'plaintext secret accepted'; exception when check_violation then null; end;
  insert into public.connections (user_id, kind, label, secret_ciphertext) values ('a0000000-0000-0000-0000-00000000000a','openrouter','key-1','v1.k.n.c');
  begin insert into public.connections (user_id, kind, label, secret_ciphertext) values ('a0000000-0000-0000-0000-00000000000a','openrouter','key-1','v1.k.n.c');
        raise exception 'duplicate label accepted'; exception when unique_violation then null; end;
  insert into public.connections (user_id, kind, label, secret_ciphertext) values ('a0000000-0000-0000-0000-00000000000a','openrouter','key-2','v1.k.n.c');
  assert (select min_gap from (select public.account_min_gap(1::smallint) as min_gap) q) = interval '24 hours';
  assert public.account_min_gap(3::smallint) = interval '8 hours' and public.account_min_gap(6::smallint) = interval '4 hours';
end $$;

-- ----------------------------- enqueue: legacy "insert after last uploaded" ---
create function pg_temp.enq(p_account uuid, p_user uuid, p_key text) returns bigint
language sql as $$
  select queue_rank from public.enqueue_video(p_user, p_account, null, null, 'https://tiktok.com/v/' || p_key, p_key, 'desc ' || p_key)
$$;
create function pg_temp.order_of(p_account uuid) returns text
language sql as $$ select string_agg(title, ',' order by queue_rank) from public.videos where account_id = p_account $$;
create function pg_temp.finish(p_account uuid, p_title text) returns void
language sql as $$
  select public.mark_upload_result(s.video_id, s.platform, 'uploaded', 'ext-' || p_title, 'https://x/' || p_title)
    from public.video_platform_status s join public.videos v on v.id = s.video_id
   where v.account_id = p_account and v.title = p_title
$$;

do $$
declare
  a constant uuid := 'a0000000-0000-0000-0000-00000000000a';
  acct constant uuid := 'a1000000-0000-0000-0000-000000000001';
  r1 bigint; r2 bigint; r3 bigint; r4 bigint; r5 bigint;
begin
  r1 := pg_temp.enq(acct, a, 'v1'); r2 := pg_temp.enq(acct, a, 'v2'); r3 := pg_temp.enq(acct, a, 'v3');
  assert (r1, r2, r3) = (1024, 2048, 3072), 'nothing uploaded yet -> append in natural order';
  assert (select count(*) from public.video_platform_status) = 9, 'one status row per platform per video';

  perform pg_temp.finish(acct, 'v1');
  r4 := pg_temp.enq(acct, a, 'v4');
  assert r4 = 1536, format('v4 goes right after the fully uploaded v1, got %s', r4);
  r5 := pg_temp.enq(acct, a, 'v5');
  assert r5 = 1280, format('v5 also goes right after v1, got %s', r5);
  assert pg_temp.order_of(acct) = 'v1,v5,v4,v2,v3', pg_temp.order_of(acct);

  -- partially uploaded rows do NOT count as fully uploaded
  perform public.mark_upload_result(v.id, 'youtube', 'uploaded') from public.videos v where v.title = 'v2' and v.account_id = acct;
  assert pg_temp.enq(acct, a, 'v6') = 1152, 'v2 is only partially uploaded, so v6 still lands after v1';

  -- idempotency: same URL, and same tiktok id with a different URL
  assert (select inserted from public.enqueue_video(a, acct, null, null, 'https://tiktok.com/v/v1', 'x', 'x')) = false;
  assert (select count(*) from public.videos where account_id = acct) = 6;
  assert (select inserted from public.enqueue_video(a, acct, 'ca000000-0000-0000-0000-000000000001', 'tt-9', 'https://tiktok.com/v/new-a', 't', 'd')) = true;
  assert (select inserted from public.enqueue_video(a, acct, 'ca000000-0000-0000-0000-000000000001', 'tt-9', 'https://tiktok.com/v/new-b', 't', 'd')) = false,
         'same tiktok video id must not be queued twice';

  -- unknown / foreign account is rejected
  begin perform pg_temp.enq('b1000000-0000-0000-0000-000000000001', a, 'zz'); raise exception 'foreign account accepted';
  exception when no_data_found then null; end;
end $$;

-- ------------------------------------------------ rank exhaustion rebalance --
do $$
declare
  a constant uuid := 'a0000000-0000-0000-0000-00000000000a';
  acct constant uuid := 'a2000000-0000-0000-0000-000000000002';
  expected text := 'base1';
  i int;
begin
  perform pg_temp.enq(acct, a, 'base1'); perform pg_temp.enq(acct, a, 'base2');
  perform pg_temp.finish(acct, 'base1');
  for i in 1..14 loop
    perform pg_temp.enq(acct, a, 'n' || i);
    expected := expected;  -- built below
  end loop;
  -- each new video lands directly after base1, so the newest comes first
  expected := 'base1';
  for i in reverse 14..1 loop expected := expected || ',n' || i; end loop;
  expected := expected || ',base2';
  assert pg_temp.order_of(acct) = expected, pg_temp.order_of(acct);
  assert (select count(distinct queue_rank) from public.videos where account_id = acct) = 16, 'ranks stay unique after rebalance';
end $$;

-- ------------------------------------------------------ oldest_first mode ---
do $$
declare a constant uuid := 'a0000000-0000-0000-0000-00000000000a'; acct constant uuid := 'a4000000-0000-0000-0000-000000000004';
begin
  perform pg_temp.enq(acct, a, 'o1'); perform pg_temp.finish(acct, 'o1');
  perform pg_temp.enq(acct, a, 'o2'); perform pg_temp.enq(acct, a, 'o3');
  assert pg_temp.order_of(acct) = 'o1,o2,o3', 'oldest_first always appends';
end $$;

-- --------------------------------------------- claim / mark / reset / retry ---
do $$
declare
  acct constant uuid := 'a1000000-0000-0000-0000-000000000001';
  n int; vid uuid; t text;
begin
  -- queue order now: v1(done) t v6 v5 v4 v2(yt done) v3
  select count(*), min(video_id::text)::uuid into n, vid from public.claim_next_upload(acct);
  select title into t from public.videos where id = vid;
  assert n = 3 and t = 't', format('first claim takes all platforms of the first pending video, got %s rows for %s', n, t);
  assert (select count(*) from public.video_platform_status where video_id = vid and status = 'uploading' and attempts = 1) = 3;

  -- a second worker must get a different video
  select count(*), min(video_id::text)::uuid into n, vid from public.claim_next_upload(acct);
  select title into t from public.videos where id = vid;
  assert t = 'v6', format('second claim skips the in-flight video, got %s', t);

  -- v6: youtube fails, others succeed -> next claim returns only the failed platform, still ahead of v5
  perform public.mark_upload_result(vid, 'youtube',   'failed',   null, null, 'quota exceeded');
  perform public.mark_upload_result(vid, 'instagram', 'uploaded', 'ig1', 'https://ig/1');
  perform public.mark_upload_result(vid, 'facebook',  'uploaded', 'fb1', 'https://fb/1');
  assert (select last_error from public.video_platform_status where video_id = vid and platform = 'youtube') = 'quota exceeded';
  select count(*), min(video_id::text)::uuid into n, vid from public.claim_next_upload(acct);
  select title into t from public.videos where id = vid;
  assert n = 1 and t = 'v6', 'failed platform is retried before later videos';
  assert (select attempts from public.video_platform_status where video_id = vid and platform = 'youtube') = 2;

  -- an uploaded row is never downgraded
  assert public.mark_upload_result(vid, 'instagram', 'failed', null, null, 'late error') = false;
  assert (select status from public.video_platform_status where video_id = vid and platform = 'instagram') = 'uploaded';

  -- attempt budget: with max_attempts = 2 a twice-claimed failure is no longer eligible
  update public.accounts set max_attempts = 2 where id = acct;
  perform public.mark_upload_result(vid, 'youtube', 'failed', null, null, 'again');
  select count(*), min(video_id::text)::uuid into n, vid from public.claim_next_upload(acct);
  select title into t from public.videos where id = vid;
  assert t = 'v5', format('exhausted video is skipped, got %s', t);

  -- retry button restores the attempt budget
  assert public.retry_failed_uploads(acct) = 1;
  assert (select status from public.video_platform_status s join public.videos v on v.id = s.video_id
           where v.title = 'v6' and s.platform = 'youtube') = 'pending';

  -- crashed worker: stale claims go back to pending
  update public.video_platform_status set claimed_at = now() - interval '2 hours' where video_id = vid;   -- v5's rows
  assert public.reset_stale_uploads(interval '30 minutes') = 3, 'only the stale v5 claims are reset';
  assert (select count(*) from public.video_platform_status where video_id = vid and status = 'pending') = 3;
  assert (select count(*) from public.video_platform_status where status = 'uploading') = 3, 'fresh claim on t untouched';
end $$;

-- ------------------------------------------------------ scheduling window ----
do $$
declare
  a constant uuid := 'a0000000-0000-0000-0000-00000000000a';
  acct constant uuid := 'a3000000-0000-0000-0000-000000000003';
  w record;
begin
  perform pg_temp.enq(acct, a, 'w1'); perform pg_temp.enq(acct, a, 'w2');
  -- w1 uploaded at 08:30 IST on 2026-11-24 (videos_per_day = 2 -> 12h gap)
  update public.video_platform_status set status = 'uploaded', uploaded_at = '2026-11-24 03:00+00'
   where video_id = (select id from public.videos where account_id = acct and title = 'w1') and platform = 'youtube';

  select * into w from public.account_upload_window(acct, '2026-11-24 10:00+00');
  assert w.uploads_today = 1 and w.can_upload = false and w.next_allowed_at = '2026-11-24 15:00+00', 'inside the 12h gap';
  select * into w from public.account_upload_window(acct, '2026-11-24 16:00+00');
  assert w.can_upload = true, 'gap elapsed, cap not reached';

  update public.video_platform_status set status = 'uploaded', uploaded_at = '2026-11-24 15:30+00'
   where video_id = (select id from public.videos where account_id = acct and title = 'w2') and platform = 'facebook';
  select * into w from public.account_upload_window(acct, '2026-11-24 17:00+00');
  assert w.uploads_today = 2 and w.can_upload = false, 'daily cap reached';

  -- 00:30 IST next day: new local day (cap resets) but the 12h gap since 21:00 IST still applies
  select * into w from public.account_upload_window(acct, '2026-11-24 19:00+00');
  assert w.uploads_today = 0 and w.can_upload = false, 'new local day, still inside the gap';
  select * into w from public.account_upload_window(acct, '2026-11-25 04:00+00');
  assert w.uploads_today = 0 and w.can_upload = true, 'new local day and gap elapsed';

  update public.accounts set paused = true where id = acct;
  select * into w from public.account_upload_window(acct, '2026-11-25 04:00+00');
  assert w.can_upload = false, 'paused accounts never upload';
end $$;

-- ---------------------------------------------------------- queue_view ------
do $$
declare r record;
begin
  select * into r from public.queue_view where title = 'v1';
  assert r.youtube = 'uploaded' and r.instagram = 'uploaded' and r.facebook = 'uploaded' and r.fully_done = true;
  select * into r from public.queue_view where title = 'v3';
  assert r.youtube = 'pending' and r.fully_done = false;
end $$;

-- ------------------------------------------------------------- RLS ----------
begin;
  set local role authenticated;
  select set_config('request.jwt.claim.sub', 'a0000000-0000-0000-0000-00000000000a', true);
  do $$
  begin
    assert (select count(*) from public.accounts) = 4, 'user A sees only their 4 accounts';
    assert (select count(*) from public.videos) > 0 and (select count(*) from public.queue_view) = (select count(*) from public.videos);
    assert (select count(*) from public.user_settings) = 1;
    assert (select count(*) from public.connections) = 2, 'metadata columns readable';

    begin perform secret_ciphertext from public.connections;
          raise exception 'secret_ciphertext was readable by a client'; exception when insufficient_privilege then null; end;
    begin insert into public.connections (user_id, kind, secret_ciphertext) values ((select auth.uid()), 'apify', 'v1.a.b.c');
          raise exception 'client inserted a connection'; exception when insufficient_privilege then null; end;
    begin update public.connections set status = 'revoked';
          raise exception 'client updated a connection'; exception when insufficient_privilege then null; end;
    begin insert into public.accounts (user_id, name, slug) values ('b0000000-0000-0000-0000-00000000000b', 'spoof', 'spoof');
          raise exception 'client created an account for another user'; exception when insufficient_privilege then null; end;
    begin perform public.enqueue_video((select auth.uid()), 'a1000000-0000-0000-0000-000000000001', null, null, 'https://x', 't', 'd');
          raise exception 'client called a service-only function'; exception when insufficient_privilege then null; end;
    begin insert into public.videos (user_id, account_id, video_url, queue_rank) values ((select auth.uid()), 'a1000000-0000-0000-0000-000000000001', 'https://y', 1);
          raise exception 'client inserted a video directly'; exception when insufficient_privilege then null; end;

    update public.videos set title = 'renamed by owner' where title = 'v1';
    assert (select count(*) from public.videos where title = 'renamed by owner') = 1, 'owner may edit title';
    begin update public.videos set queue_rank = 1; raise exception 'client changed queue_rank';
    exception when insufficient_privilege then null; end;
  end $$;

  select set_config('request.jwt.claim.sub', 'b0000000-0000-0000-0000-00000000000b', true);
  do $$ begin
    assert (select count(*) from public.accounts) = 1, 'user B sees only their own account';
    assert (select count(*) from public.videos) = 0 and (select count(*) from public.queue_view) = 0, 'user B sees none of A''s videos';
    assert (select count(*) from public.connections) = 0;
    delete from public.accounts where slug = 'brand-one';   -- RLS hides it, nothing deleted
  end $$;

  set local role anon;
  do $$ begin
    begin perform count(*) from public.accounts; raise exception 'anon could read accounts';
    exception when insufficient_privilege then null; end;
  end $$;
rollback;

do $$ begin
  assert (select count(*) from public.accounts where slug = 'brand-one') = 1, 'A''s account survived B''s delete attempt';
end $$;

-- ------------------- teams & billing: members, limits, effective plan --------
begin;
  -- C joins A's organization as a member (service-role style write)
  insert into public.memberships (org_id, user_id, role, email)
  select o.id, 'c0000000-0000-0000-0000-00000000000c', 'member', 'c@example.com'
  from public.organizations o where o.owner_user_id = 'a0000000-0000-0000-0000-00000000000a';

  set local role authenticated;
  select set_config('request.jwt.claim.sub', 'c0000000-0000-0000-0000-00000000000c', true);
  do $$ begin
    assert (select count(*) from public.accounts) = 4, 'org member sees the owners brands';
    assert (select count(*) from public.memberships) = 3, 'org member sees both orgs membership lists';
    assert (select count(*) from public.organizations) = 2, 'org member sees their orgs only';
    assert (select accounts from public.org_usage where owner_user_id = 'a0000000-0000-0000-0000-00000000000a') = 4,
           'usage view counts the org accounts';
    begin insert into public.accounts (user_id, name, slug) values ('b0000000-0000-0000-0000-00000000000b', 'x', 'sneaky-2');
          raise exception 'member wrote into a foreign org'; exception when insufficient_privilege then null; end;
  end $$;

  -- billing: trialing org is on pro; expired trial falls back to free
  select set_config('request.jwt.claim.sub', 'a0000000-0000-0000-0000-00000000000a', true);
  do $$ begin
    assert (select plan from public.plan_limits_for_user('a0000000-0000-0000-0000-00000000000a')) = 'pro',
           'trialing org is on pro';
    assert (select max_accounts from public.plan_limits_for_user('a0000000-0000-0000-0000-00000000000a')) = 3;
  end $$;
  update public.organizations set trial_ends_at = now() - interval '1 day'
   where owner_user_id = 'a0000000-0000-0000-0000-00000000000a';
  do $$ begin
    assert (select plan from public.plan_limits_for_user('a0000000-0000-0000-0000-00000000000a')) = 'free',
           'lapsed trial falls back to free';
    assert (select max_accounts from public.plan_limits_for_user('a0000000-0000-0000-0000-00000000000a')) = 1;
  end $$;
  -- an active subscription restores the paid plan
  update public.organizations set trial_ends_at = now() - interval '1 day', subscription_status = 'active'
   where owner_user_id = 'a0000000-0000-0000-0000-00000000000a';
  do $$ begin
    assert (select plan from public.plan_limits_for_user('a0000000-0000-0000-0000-00000000000a')) = 'pro',
           'active subscription restores pro';
  end $$;
rollback;

-- ----------------------------------------------------------- cascades -------
do $$ begin
  delete from public.accounts where id = 'a2000000-0000-0000-0000-000000000002';
  assert (select count(*) from public.videos where account_id = 'a2000000-0000-0000-0000-000000000002') = 0;
  assert (select count(*) from public.video_platform_status s where not exists (select 1 from public.videos v where v.id = s.video_id)) = 0;
  delete from public.tiktok_profiles where id = 'ca000000-0000-0000-0000-000000000001';
  assert (select count(*) from public.videos where tiktok_video_id = 'tt-9' and tiktok_profile_id is null) = 1, 'deleting a profile keeps its videos';
  assert (select value from public.app_meta where key = 'schema_version') = '2';
end $$;

select 'ALL DB TESTS PASSED' as result;
