import { NextResponse } from "next/server";
import { badRequest, requireUser, serverError, unauthorized } from "@/lib/api";

export const dynamic = "force-dynamic";

export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const { data, error } = await auth.db
    .from("user_settings")
    .select("ai_provider,ai_primary_model,ai_fallback_model,ai_requests_per_minute,apify_actor_id,scrape_interval_hours,timezone,notify_on_success,notify_on_failure,notify_summary")
    .eq("user_id", auth.userId)
    .maybeSingle();
  if (error) return serverError(error.message);
  return NextResponse.json({ settings: data });
}

export async function PATCH(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  if (!body) return badRequest("invalid JSON body");

  const values: Record<string, unknown> = {};
  if (body.ai_provider !== undefined) {
    if (body.ai_provider !== "openrouter" && body.ai_provider !== "nvidia") {
      return badRequest("ai_provider must be openrouter or nvidia");
    }
    values.ai_provider = body.ai_provider;
  }
  if (body.ai_primary_model !== undefined) {
    const model = String(body.ai_primary_model).trim();
    values.ai_primary_model = model || null;
  }
  if (body.ai_fallback_model !== undefined) {
    const model = String(body.ai_fallback_model).trim();
    values.ai_fallback_model = model || null;
  }
  if (body.apify_actor_id !== undefined) {
    const actor = String(body.apify_actor_id).trim();
    if (!actor || actor.length > 120) return badRequest("apify_actor_id must be 1-120 characters");
    values.apify_actor_id = actor;
  }
  if (body.scrape_interval_hours !== undefined) {
    const n = Number(body.scrape_interval_hours);
    if (!Number.isInteger(n) || n < 1 || n > 168) {
      return badRequest("scrape_interval_hours must be 1-168");
    }
    values.scrape_interval_hours = n;
  }
  if (body.ai_requests_per_minute !== undefined) {
    const n = Number(body.ai_requests_per_minute);
    if (!Number.isInteger(n) || n < 1 || n > 600) {
      return badRequest("ai_requests_per_minute must be 1-600");
    }
    values.ai_requests_per_minute = n;
  }
  if (Object.keys(values).length === 0) return badRequest("nothing to update");

  const { data, error } = await auth.db
    .from("user_settings")
    .update(values)
    .eq("user_id", auth.userId)
    .select()
    .single();
  if (error) return serverError(error.message);
  return NextResponse.json({ settings: data });
}
