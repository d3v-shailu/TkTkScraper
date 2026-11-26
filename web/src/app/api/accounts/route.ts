import { NextResponse } from "next/server";
import { badRequest, requireUser, serverError, unauthorized } from "@/lib/api";
import { normalizePostingTimes } from "@/lib/schedule";

export const dynamic = "force-dynamic";

interface AccountPayload {
  name?: unknown;
  timezone?: unknown;
  videos_per_day?: unknown;
  posting_times?: unknown;
  enabled_platforms?: unknown;
  queue_mode?: unknown;
  paused?: unknown;
}

function sanitize(
  body: AccountPayload,
): { ok: false; error: string } | { ok: true; values: Record<string, unknown> } {
  const values: Record<string, unknown> = {};
  if (body.name !== undefined) {
    const name = String(body.name).trim();
    if (!name || name.length > 80) return { ok: false, error: "name must be 1-80 characters" };
    values.name = name;
    values.slug = name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 63) || `brand-${Date.now()}`;
  }
  if (body.timezone !== undefined) values.timezone = String(body.timezone);
  if (body.videos_per_day !== undefined) {
    const n = Number(body.videos_per_day);
    if (!Number.isInteger(n) || n < 1 || n > 6) return { ok: false, error: "videos_per_day must be 1-6" };
    values.videos_per_day = n;
  }
  if (body.posting_times !== undefined) {
    const times = normalizePostingTimes(body.posting_times);
    if (times.length === 0) return { ok: false, error: "at least one valid posting time (HH:MM) is required" };
    values.posting_times = times;
  }
  if (body.enabled_platforms !== undefined) {
    const platforms = body.enabled_platforms;
    if (
      !Array.isArray(platforms) ||
      platforms.length === 0 ||
      !platforms.every((p) => ["youtube", "instagram", "facebook"].includes(String(p)))
    ) {
      return { ok: false, error: "enabled_platforms must be a non-empty list of youtube/instagram/facebook" };
    }
    values.enabled_platforms = platforms;
  }
  if (body.queue_mode !== undefined) {
    if (body.queue_mode !== "newest_first" && body.queue_mode !== "oldest_first") {
      return { ok: false, error: "queue_mode must be newest_first or oldest_first" };
    }
    values.queue_mode = body.queue_mode;
  }
  if (body.paused !== undefined) values.paused = Boolean(body.paused);
  return { ok: true, values };
}

export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const { data, error } = await auth.db
    .from("accounts")
    .select("*")
    .order("created_at", { ascending: true });
  if (error) return serverError(error.message);
  return NextResponse.json({ accounts: data ?? [] });
}

export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as AccountPayload | null;
  if (!body) return badRequest("invalid JSON body");
  const result = sanitize(body);
  if (!result.ok) return badRequest(result.error);
  const { data, error } = await auth.db.from("accounts").insert(result.values).select().single();
  if (error) return serverError(error.message);
  return NextResponse.json({ account: data }, { status: 201 });
}

export async function PATCH(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as (AccountPayload & { id?: unknown }) | null;
  if (!body?.id || typeof body.id !== "string") return badRequest("id is required");
  const result = sanitize(body);
  if (!result.ok) return badRequest(result.error);
  const { data, error } = await auth.db
    .from("accounts")
    .update(result.values)
    .eq("id", body.id)
    .select()
    .single();
  if (error) return serverError(error.message);
  return NextResponse.json({ account: data });
}
