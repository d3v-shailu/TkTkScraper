import { NextResponse } from "next/server";
import {
  actorHasRole,
  badRequest,
  dbErrorMessage,
  requireUser,
  resolveActor,
  serverError,
  unauthorized,
} from "@/lib/api";

export const dynamic = "force-dynamic";

/** GET: the members of the acting user's organization. */
export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const actor = await resolveActor(auth);
  if (!actor.orgId) return NextResponse.json({ members: [], org: null });
  const { data, error } = await auth.db
    .from("memberships")
    .select("id,user_id,role,email,created_at")
    .eq("org_id", actor.orgId)
    .order("created_at", { ascending: true });
  if (error) return serverError(error.message);
  return NextResponse.json({ members: data ?? [], orgId: actor.orgId, role: actor.role });
}

/** POST: invite a teammate by email (Supabase sends the invite when the user is new). */
export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const actor = await resolveActor(auth);
  if (!actor.orgId) return serverError("no organization found for this user");
  if (!actorHasRole(actor, ["owner", "admin"])) {
    return badRequest("only owners and admins can invite teammates");
  }
  const body = (await request.json().catch(() => null)) as { email?: unknown } | null;
  const email = String(body?.email ?? "").trim().toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return badRequest("a valid email is required");

  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  // Already on the team?
  const { data: existing } = await admin
    .from("memberships")
    .select("id")
    .eq("org_id", actor.orgId)
    .eq("email", email)
    .maybeSingle();
  if (existing) return badRequest("that email is already on the team");

  // Invite (or re-invite) via Supabase Auth; this creates the user if needed.
  const { data: invited, error: inviteError } = await admin.auth.admin.inviteUserByEmail(email);
  const invitedUser = (invited as { user?: { id?: string } } | null)?.user;
  const userId = invitedUser?.id;
  if (inviteError || !userId) {
    return serverError(inviteError?.message ?? "could not invite that email");
  }
  const { error } = await admin.from("memberships").insert({
    org_id: actor.orgId,
    user_id: userId,
    email,
    role: "member",
  });
  if (error) return serverError(dbErrorMessage(error));
  const { audit } = await import("@/lib/audit");
  await audit(admin, {
    userId: auth.userId,
    action: "team.invited",
    target: userId,
    detail: { email },
  });
  return NextResponse.json({ ok: true }, { status: 201 });
}

/** DELETE: remove a teammate (?id=<membership id>). Owners cannot be removed. */
export async function DELETE(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const actor = await resolveActor(auth);
  if (!actor.orgId) return serverError("no organization found for this user");
  if (!actorHasRole(actor, ["owner", "admin"])) {
    return badRequest("only owners and admins can remove teammates");
  }
  const id = new URL(request.url).searchParams.get("id");
  if (!id) return badRequest("id query parameter is required");
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { data: member } = await admin
    .from("memberships")
    .select("id,role,user_id")
    .eq("id", id)
    .eq("org_id", actor.orgId)
    .maybeSingle();
  if (!member) return badRequest("membership not found in this organization");
  if (member.role === "owner") return badRequest("the owner cannot be removed");
  if (member.user_id === actor.userId) return badRequest("you cannot remove yourself");
  const { error } = await admin.from("memberships").delete().eq("id", id);
  if (error) return serverError(dbErrorMessage(error));
  const { audit } = await import("@/lib/audit");
  await audit(admin, {
    userId: auth.userId,
    action: "team.removed",
    target: id,
    detail: { membership_user_id: member.user_id },
  });
  return NextResponse.json({ ok: true });
}
