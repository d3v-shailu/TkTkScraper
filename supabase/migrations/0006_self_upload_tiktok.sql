-- =============================================================================
-- ReelFlow  |  0006_self_upload_tiktok  |  TikTok publishing + self-uploads
--
-- * connections of kind 'tiktok' are per-brand platform connections now.
-- * queue_view exposes the tiktok status column like the other platforms.
-- * Self-uploads need no schema change: they are ordinary `videos` rows with
--   tiktok_profile_id = null and video_url pointing at the Storage bucket
--   (the unique (account_id, video_url) constraint doubles as the dedup key,
--   and enqueue_video already accepts a null profile).
-- =============================================================================

alter table public.connections drop constraint connections_scope;
alter table public.connections
  add constraint connections_scope
  check ((kind in ('youtube', 'facebook', 'instagram', 'tiktok')) = (account_id is not null));

create or replace view public.queue_view with (security_invoker = true) as
select v.id, v.user_id, v.account_id, v.tiktok_profile_id, v.video_url, v.title, v.description,
       v.queue_rank, v.created_at,
       (array_agg(s.status) filter (where s.platform = 'youtube'))[1]   as youtube,
       (array_agg(s.status) filter (where s.platform = 'instagram'))[1] as instagram,
       (array_agg(s.status) filter (where s.platform = 'facebook'))[1]  as facebook,
       (array_agg(s.status) filter (where s.platform = 'tiktok'))[1]    as tiktok,
       coalesce(bool_and(s.status in ('uploaded', 'skipped')), false)   as fully_done
  from public.videos v
  left join public.video_platform_status s on s.video_id = v.id
 group by v.id;

update public.app_meta set value = '5' where key = 'schema_version';
