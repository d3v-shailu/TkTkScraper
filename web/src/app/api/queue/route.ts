import { NextResponse } from "next/server";
import { badRequest, requireUser, serverError, unauthorized } from "@/lib/api";
import { supabaseAdmin } from "@/lib/supabase/admin";

export const dynamic = "force-dynamic";

/** Queue view: videos with their per-platform statuses, oldest-rank first. */
export async function GET(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const params = new URL(request.url).searchParams;
  const accountId = params.get("account_id");
  const limit = Math.min(Number(params.get("limit") ?? 50) || 50, 200);

  let query = auth.db
    .from("videos")
    .select("id,account_id,title,description,video_url,queue_rank,created_at,video_platform_status(status,platform,attempts,last_error,external_url,uploaded_at)")
    .order("queue_rank", { ascending: true })
    .limit(limit);
  if (accountId) query = query.eq("account_id", accountId);
  const { data, error } = await query;
  if (error) return serverError(error.message);
  return NextResponse.json({ videos: data ?? [] });
}

/** POST: retry failed uploads for an account (service-role RPC, ownership checked first). */
export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as { account_id?: unknown } | null;
  const accountId = typeof body?.account_id === "string" ? body.account_id : "";
  if (!accountId) return badRequest("account_id is required");

  const { data: owned, error: checkError } = await auth.db
    .from("accounts")
    .select("id")
    .eq("id", accountId)
    .maybeSingle();
  if (checkError) return serverError(checkError.message);
  if (!owned) return badRequest("account not found for this user");

  const { error } = await supabaseAdmin().rpc("retry_failed_uploads", {
    p_account_id: accountId,
    p_video_id: null,
  });
  if (error) return serverError(error.message);
  return NextResponse.json({ ok: true });
}
