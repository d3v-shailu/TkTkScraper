/** GET: public status probe — no auth, no row data, safe to expose. */
export async function GET() {
  let database = false;
  let workerSeenSeconds: number | null = null;
  let schemaVersion: string | null = null;
  try {
    const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
    const { data, error } = await admin.rpc("public_status");
    if (!error) {
      database = true;
      const row = (data as { worker_seen_seconds: number | null; schema_version: string }[] | null)?.[0];
      workerSeenSeconds = row?.worker_seen_seconds ?? null;
      schemaVersion = row?.schema_version ?? null;
    }
  } catch {
    database = false;
  }
  return Response.json(
    {
      web: "ok",
      database: database ? "ok" : "unavailable",
      worker_seen_seconds: workerSeenSeconds,
      schema_version: schemaVersion,
      checked_at: new Date().toISOString(),
    },
    { headers: { "cache-control": "no-store" } },
  );
}
