import { requireUser, serverError, unauthorized } from "@/lib/api";

export const dynamic = "force-dynamic";

/** GET: GDPR data export — every row this user owns as one JSON download.
 *  Secrets are never exported (the column is not even readable by design). */
export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const uid = auth.userId;

  const [accounts, profiles, videos, statuses, runs, logs, connections, memberships] =
    await Promise.all([
      admin.from("accounts").select("*").eq("user_id", uid),
      admin.from("tiktok_profiles").select("*").eq("user_id", uid),
      admin.from("videos").select("*").eq("user_id", uid),
      admin.from("video_platform_status").select("*").eq("user_id", uid),
      Promise.all([
        admin.from("scrape_runs").select("*").eq("user_id", uid).limit(1000),
        admin.from("upload_runs").select("*").eq("user_id", uid).limit(1000),
      ]),
      admin.from("activity_logs").select("*").eq("user_id", uid).limit(1000),
      admin
        .from("connections")
        .select("id,account_id,kind,label,priority,metadata,status,created_at")
        .eq("user_id", uid),
      admin.from("memberships").select("org_id,role,email,created_at").eq("user_id", uid),
    ]);

  const error = [accounts, profiles, videos, statuses, logs, connections, memberships].find(
    (r) => r.error,
  )?.error;
  if (error) return serverError(error.message);

  const body = {
    exported_at: new Date().toISOString(),
    user_id: uid,
    accounts: accounts.data ?? [],
    tiktok_profiles: profiles.data ?? [],
    videos: videos.data ?? [],
    video_platform_status: statuses.data ?? [],
    scrape_runs: runs[0].data ?? [],
    upload_runs: runs[1].data ?? [],
    activity_logs: logs.data ?? [],
    connections: connections.data ?? [],
    memberships: memberships.data ?? [],
  };
  return new Response(JSON.stringify(body, null, 2), {
    headers: {
      "content-type": "application/json",
      "content-disposition": `attachment; filename="reelflow-export-${uid.slice(0, 8)}.json"`,
    },
  });
}
