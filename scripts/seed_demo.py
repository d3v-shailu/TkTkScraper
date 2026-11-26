"""Seed demo data into a LOCAL Supabase (development only — dummy credentials!).

Usage:
    ENCRYPTION_KEY=... USER_ID=... python scripts/seed_demo.py | \
        docker exec -i supabase_db_TikTokUploader psql -U postgres -d postgres -v ON_ERROR_STOP=1

Every credential seeded here is a clearly-marked dummy value. The pipeline will
log errors when it tries to use them — that is expected and safe.
"""

from __future__ import annotations

import os
import sys
import uuid

from reelflow_worker.crypto import Cipher, connection_aad, parse_key

USER_ID = os.environ["USER_ID"]
KEY = parse_key(os.environ["ENCRYPTION_KEY"])
cipher = Cipher(KEY)

ACCOUNT_ID = "d1000000-0000-0000-0000-000000000001"
PROFILE_STREET = "d2000000-0000-0000-0000-000000000001"
PROFILE_TRAVEL = "d2000000-0000-0000-0000-000000000002"


def esc(text: str) -> str:
    return text.replace("'", "''")


def connection(kind: str, secret: str, metadata: dict, account_id: str | None, label: str) -> str:
    cid = str(uuid.uuid4())
    token = cipher.encrypt(secret, connection_aad(cid))
    meta = ", ".join(f"'{esc(k)}', '{esc(v)}'" for k, v in metadata.items())
    meta_sql = f"jsonb_build_object({meta})" if meta else "'{}'::jsonb"
    acct = f"'{account_id}'" if account_id else "null"
    return (
        f"insert into public.connections (id, user_id, account_id, kind, label, "
        f"secret_ciphertext, metadata) values ('{cid}', '{USER_ID}', {acct}, '{kind}', "
        f"'{label}', '{token}', {meta_sql});"
    )


def video(profile_id: str | None, tiktok_id: str, url: str, title: str, description: str) -> str:
    prof = f"'{profile_id}'" if profile_id else "null"
    tid = f"'{tiktok_id}'" if tiktok_id else "null"
    return (
        f"select public.enqueue_video('{USER_ID}', '{ACCOUNT_ID}', {prof}, {tid}, "
        f"'{url}', '{esc(title)}', '{esc(description)}');"
    )


lines = [
    # --- account -------------------------------------------------------------
    f"insert into public.accounts (id, user_id, name, slug, timezone, region, "
    f"videos_per_day, enabled_platforms, queue_mode) values "
    f"('{ACCOUNT_ID}', '{USER_ID}', 'Demo Brand', 'demo-brand', 'Asia/Kolkata', 'india', "
    f"2, array['youtube','instagram','facebook']::public.platform[], 'newest_first') "
    f"on conflict do nothing;",
    # --- tiktok profiles -----------------------------------------------------
    f"insert into public.tiktok_profiles (id, user_id, account_id, username, theme) values "
    f"('{PROFILE_STREET}', '{USER_ID}', '{ACCOUNT_ID}', 'creator.one', 'street food reviews') "
    f"on conflict do nothing;",
    f"insert into public.tiktok_profiles (id, user_id, account_id, username, theme) values "
    f"('{PROFILE_TRAVEL}', '{USER_ID}', '{ACCOUNT_ID}', 'travel.diaries', 'budget travel tips') "
    f"on conflict do nothing;",
    # --- account-wide connections (dummy tokens) ------------------------------
    connection("apify", "dummy_apify_token_REPLACE_ME", {}, None, "default"),
    connection("openrouter", "dummy_openrouter_key_REPLACE_ME", {}, None, "default"),
    connection("telegram", "dummy_telegram_bot_token_REPLACE_ME", {"chat_id": "123456789"}, None, "default"),
    # --- per-account platform connections (dummy) -----------------------------
    connection(
        "youtube",
        '{"refresh_token":"dummy_yt_refresh_token","client_id":"dummy.apps.googleusercontent.com",'
        '"client_secret":"dummy_yt_client_secret"}',
        {"channel_title": "Demo Channel"},
        ACCOUNT_ID,
        "default",
    ),
    connection(
        "facebook",
        '{"access_token":"dummy_fb_page_token"}',
        {"page_id": "123456789012345"},
        ACCOUNT_ID,
        "default",
    ),
    connection(
        "instagram",
        '{"access_token":"dummy_ig_access_token"}',
        {"ig_user_id": "17841400000000001"},
        ACCOUNT_ID,
        "default",
    ),
    # --- queued videos (enqueue_video assigns rank + platform rows) -----------
    video(PROFILE_STREET, "7301111111111111111",
          "https://www.tiktok.com/@creator.one/video/7301111111111111111",
          "", ""),
    video(PROFILE_STREET, "7302222222222222222",
          "https://www.tiktok.com/@creator.one/video/7302222222222222222",
          "", ""),
    video(PROFILE_TRAVEL, "7303333333333333333",
          "https://www.tiktok.com/@travel.diaries/video/7303333333333333333",
          "", ""),
    video(None, None, "https://www.tiktok.com/@creator.one/video/7304444444444444444",
          "Manual add", "Added by hand to test the queue."),
    # --- one already-uploaded row so the dashboard shows history --------------
    f"""do $$ declare v uuid; begin
      select id into v from public.videos
        where user_id = '{USER_ID}' and tiktok_video_id = '7301111111111111111';
      update public.video_platform_status s set status = 'uploaded', uploaded_at = now(),
        external_url = 'https://youtu.be/demo-video-1'
        where s.video_id = v and s.platform = 'youtube';
    end $$;""",
]

sys.stdout.write("\n".join(lines) + "\n")
