import { dbErrorMessage } from "@/lib/api";
import { EnvError, serverEnv } from "@/lib/env";
import { supabaseAdmin } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";
const REQUIRED_SCHEMA_VERSION = 2;

/** Readiness: configuration is valid and the database schema is migrated. */
export async function GET() {
  try {
    serverEnv();
  } catch (e) {
    const reason = e instanceof EnvError ? e.message : "invalid configuration";
    return Response.json({ status: "unavailable", reason }, { status: 503 });
  }
  let data: { value: string } | null = null;
  let failure: string | null = null;
  try {
    const res = await supabaseAdmin().from("app_meta").select("value").eq("key", "schema_version").maybeSingle();
    data = res.data as { value: string } | null;
    failure = res.error ? dbErrorMessage(res.error) : null;
  } catch (e) {
    failure = e instanceof Error ? e.message : "database not reachable";
  }
  if (failure || !data) {
    return Response.json(
      {
        status: "unavailable",
        reason:
          failure ??
          "schema_version row missing from app_meta — apply supabase/bundle.sql to this project",
      },
      { status: 503 },
    );
  }
  const version = Number(data.value);
  if (!Number.isInteger(version) || version < REQUIRED_SCHEMA_VERSION) {
    return Response.json(
      { status: "unavailable", reason: `database schema v${data.value} is older than required v${REQUIRED_SCHEMA_VERSION}` },
      { status: 503 },
    );
  }
  return Response.json({ status: "ready", schema_version: version });
}
