-- Purge the dummy/demo data seeded by scripts/seed_demo.py from the LOCAL Supabase.
-- Run while the local stack is up:
--   docker exec -i supabase_db_TikTokUploader psql -U postgres -d postgres -v ON_ERROR_STOP=1 \
--     < scripts/purge_demo_data.sql
--
-- Every statement targets only the fixed demo ids / clearly-dummy tokens from seed_demo.py.
-- Real data you added through the dashboard is left untouched.

begin;

-- queue platform status + videos belonging to the demo account
delete from public.video_platform_status s
  using public.videos v
  where s.video_id = v.id and v.account_id = 'd1000000-0000-0000-0000-000000000001';

delete from public.videos
  where account_id = 'd1000000-0000-0000-0000-000000000001';

-- demo tiktok profiles
delete from public.tiktok_profiles
  where id in (
    'd2000000-0000-0000-0000-000000000001',
    'd2000000-0000-0000-0000-000000000002'
  );

-- dummy connections: exactly the rows seed_demo.py created —
-- account-wide (account_id is null), label 'default', one per seeded kind.
-- If you added REAL connections through the dashboard with the same shape,
-- review this block before running it.
delete from public.connections
  where account_id is null
    and label = 'default'
    and kind in ('apify', 'openrouter', 'nvidia', 'telegram');

delete from public.connections
  where account_id = 'd1000000-0000-0000-0000-000000000001';

-- the demo brand itself
delete from public.accounts
  where id = 'd1000000-0000-0000-0000-000000000001'
    and name = 'Demo Brand';

commit;

-- Optional full local reset (destroys ALL local data, not just the demo rows):
-- begin;
--   truncate public.video_platform_status, public.videos, public.tiktok_profiles,
--     public.connections, public.accounts, public.runs, public.logs cascade;
-- commit;
