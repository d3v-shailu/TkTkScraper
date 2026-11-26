import { NextResponse } from "next/server";
import { badRequest, requireUser, serverError, unauthorized } from "@/lib/api";

export const dynamic = "force-dynamic";

const USERNAME = /^[a-z0-9._]{1,64}$/;

export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const { data, error } = await auth.db
    .from("tiktok_profiles")
    .select("*")
    .order("created_at", { ascending: true });
  if (error) return serverError(error.message);
  return NextResponse.json({ profiles: data ?? [] });
}

export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as {
    account_id?: unknown;
    username?: unknown;
    theme?: unknown;
    video_limit?: unknown;
  } | null;
  if (!body) return badRequest("invalid JSON body");
  const accountId = typeof body.account_id === "string" ? body.account_id : "";
  const username = String(body.username ?? "")
    .trim()
    .toLowerCase()
    .replace(/^@/, "");
  if (!accountId) return badRequest("account_id is required");
  if (!USERNAME.test(username)) {
    return badRequest("username must be lowercase letters/digits/dots/underscores (no @)");
  }
  const videoLimit = Number(body.video_limit ?? 50);
  if (!Number.isInteger(videoLimit) || videoLimit < 1 || videoLimit > 5000) {
    return badRequest("video_limit must be 1-5000");
  }
  const theme = typeof body.theme === "string" ? body.theme.trim().slice(0, 60) : null;
  const { data, error } = await auth.db
    .from("tiktok_profiles")
    .insert({
      account_id: accountId,
      username,
      theme: theme || null,
      video_limit: videoLimit,
    })
    .select()
    .single();
  if (error) return serverError(error.message);
  return NextResponse.json({ profile: data }, { status: 201 });
}

export async function PATCH(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as {
    id?: unknown;
    active?: unknown;
    theme?: unknown;
  } | null;
  if (!body || typeof body.id !== "string") return badRequest("id is required");
  const values: Record<string, unknown> = {};
  if (body.active !== undefined) values.active = Boolean(body.active);
  if (body.theme !== undefined) {
    const theme = String(body.theme).trim();
    values.theme = theme ? theme.slice(0, 60) : null;
  }
  if (Object.keys(values).length === 0) return badRequest("nothing to update");
  const { data, error } = await auth.db
    .from("tiktok_profiles")
    .update(values)
    .eq("id", body.id)
    .select()
    .single();
  if (error) return serverError(error.message);
  return NextResponse.json({ profile: data });
}

export async function DELETE(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const id = new URL(request.url).searchParams.get("id");
  if (!id) return badRequest("id query parameter is required");
  const { error } = await auth.db.from("tiktok_profiles").delete().eq("id", id);
  if (error) return serverError(error.message);
  return NextResponse.json({ ok: true });
}
