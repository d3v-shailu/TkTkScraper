-- =============================================================================
-- ReelFlow  |  0007_video_metrics  |  post-publish analytics snapshots
--
-- One row per (video, platform): the latest view/like/comment/share counts the
-- worker fetched from the platform. Written only by the service role (the
-- metrics cycle); readable by the owner and org members.
-- =============================================================================

create table public.video_metrics (
  video_id   uuid not null,
  platform   public.platform not null,
  user_id    uuid not null,
  views      bigint not null default 0 check (views >= 0),
  likes      bigint not null default 0 check (likes >= 0),
  comments   bigint not null default 0 check (comments >= 0),
  shares     bigint not null default 0 check (shares >= 0),
  fetched_at timestamptz not null default now(),
  primary key (video_id, platform),
  foreign key (video_id, user_id) references public.videos (id, user_id) on delete cascade
);
create index video_metrics_recent on public.video_metrics (user_id, fetched_at desc);

alter table public.video_metrics enable row level security;

create policy video_metrics_select on public.video_metrics for select to authenticated
  using (public.can_access_user(user_id));

revoke all on public.video_metrics from anon, authenticated;
grant select on public.video_metrics to authenticated;

update public.app_meta set value = '6' where key = 'schema_version';
