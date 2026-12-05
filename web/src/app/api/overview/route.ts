import { NextResponse } from "next/server";
import { requireUser, serverError, unauthorized } from "@/lib/api";

export const dynamic = "force-dynamic";

interface VpsRow {
  status: string;
  uploaded_at: string | null;
}

interface VideoRow {
  account_id: string;
  video_platform_status: VpsRow[] | null;
}

/** Overview stats + recent activity for the dashboard home. */
export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();

  const [accountsRes, videosRes, runsRes, logsRes, connectionsRes, metricsRes] = await Promise.all([
    auth.db.from("accounts").select("id,name,paused,timezone,videos_per_day,enabled_platforms"),
    auth.db
      .from("videos")
      .select("account_id,video_platform_status(status,uploaded_at)")
      .order("queue_rank", { ascending: true })
      .limit(500),
    auth.db
      .from("upload_runs")
      .select("status,uploaded,failed,skipped,started_at")
      .order("started_at", { ascending: false })
      .limit(10),
    auth.db
      .from("activity_logs")
      .select("id,level,source,message,context,account_id,created_at")
      .order("created_at", { ascending: false })
      .limit(12),
    auth.db
      .from("connections")
      .select("id,kind,label,status,account_id"),
    auth.db.from("video_metrics").select("views,likes,comments,shares").limit(2000),
  ]);

  const error =
    accountsRes.error || videosRes.error || runsRes.error || logsRes.error || connectionsRes.error;
  if (error) return serverError(error.message);

  // dead-man switch: when did a worker last heartbeat? (service-role table)
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { data: heartbeat } = await admin
    .from("worker_status")
    .select("heartbeat_at,version")
    .limit(1);
  const workerLastSeen = heartbeat?.[0]?.heartbeat_at ?? null;

  const metricRows = (metricsRes.data ?? []) as {
    views: number;
    likes: number;
    comments: number;
    shares: number;
  }[];
  const metrics = metricRows.reduce(
    (acc, m) => ({
      views: acc.views + Number(m.views || 0),
      likes: acc.likes + Number(m.likes || 0),
      comments: acc.comments + Number(m.comments || 0),
      shares: acc.shares + Number(m.shares || 0),
    }),
    { views: 0, likes: 0, comments: 0, shares: 0 },
  );

  const videos = (videosRes.data ?? []) as VideoRow[];
  const statuses = videos.flatMap((v) => v.video_platform_status ?? []);
  const dayAgo = Date.now() - 24 * 3600 * 1000;
  const byStatus: Record<string, number> = {};
  let uploadedToday = 0;
  for (const s of statuses) {
    byStatus[s.status] = (byStatus[s.status] ?? 0) + 1;
    if (s.status === "uploaded" && s.uploaded_at && Date.parse(s.uploaded_at) > dayAgo) {
      uploadedToday += 1;
    }
  }
  const done = statuses.filter((s) => s.status === "uploaded").length;
  const attempted = done + statuses.filter((s) => s.status === "failed").length;

  return NextResponse.json({
    stats: {
      accounts: (accountsRes.data ?? []).length,
      paused: (accountsRes.data ?? []).filter((a) => a.paused).length,
      queued: byStatus["pending"] ?? 0,
      uploaded: done,
      failed: byStatus["failed"] ?? 0,
      uploaded_today: uploadedToday,
      success_rate: attempted > 0 ? done / attempted : null,
    },
    recent_runs: runsRes.data ?? [],
    logs: logsRes.data ?? [],
    metrics,
    worker_last_seen: workerLastSeen,
    connections: (connectionsRes.data ?? []).map((c) => ({
      id: c.id,
      kind: c.kind,
      label: c.label,
      status: c.status,
      account_id: c.account_id,
    })),
  });
}
