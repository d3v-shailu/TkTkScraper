import { NextResponse } from "next/server";
import { requireUser, serverError, unauthorized } from "@/lib/api";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const params = new URL(request.url).searchParams;
  const level = params.get("level");
  const limit = Math.min(Number(params.get("limit") ?? 60) || 60, 200);

  let query = auth.db
    .from("activity_logs")
    .select("id,level,source,message,context,account_id,created_at")
    .order("created_at", { ascending: false })
    .limit(limit);
  if (level && ["debug", "info", "warn", "error"].includes(level)) {
    query = query.eq("level", level);
  }
  const { data, error } = await query;
  if (error) return serverError(error.message);
  return NextResponse.json({ logs: data ?? [] });
}
