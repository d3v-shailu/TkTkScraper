import { NextResponse } from "next/server";
import { randomUUID } from "node:crypto";
import {
  badRequest,
  dbErrorMessage,
  requireUser,
  resolveActor,
  serverError,
  unauthorized,
} from "@/lib/api";
import { buildCipher, sealSecret } from "@/lib/cipher";
import { buildConnectionPayload, kindSpec } from "@/lib/connections";

export const dynamic = "force-dynamic";

/** GET: connection rows WITHOUT any secret material (column is not even readable). */
export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const { data, error } = await auth.db
    .from("connections")
    .select("id,account_id,kind,label,priority,metadata,status,status_message,expires_at,last_checked_at")
    .order("created_at", { ascending: true });
  if (error) return serverError(error.message);
  return NextResponse.json({ connections: data ?? [] });
}

/** POST: encrypt the secret with the connection id bound in, then insert via service role. */
export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const actor = await resolveActor(auth);
  const body = (await request.json().catch(() => null)) as {
    kind?: unknown;
    account_id?: unknown;
    label?: unknown;
    values?: unknown;
  } | null;
  if (!body || typeof body.kind !== "string") return badRequest("kind is required");
  const spec = kindSpec(body.kind);
  if (!spec) return badRequest(`unknown kind ${body.kind}`);

  const accountId =
    spec.perAccount && typeof body.account_id === "string" ? body.account_id : null;
  if (spec.perAccount && !accountId) return badRequest(`${spec.title} connections belong to a brand`);

  const values = (body.values ?? {}) as Record<string, string>;
  const built = buildConnectionPayload(body.kind, values);
  if (!built.ok) return badRequest(built.error);

  const label = (typeof body.label === "string" && body.label.trim() || "default").slice(0, 60);
  const connectionId = randomUUID();
  const cipher = buildCipher();
  const ciphertext = sealSecret(cipher, connectionId, built.secret);

  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { data, error } = await admin
    .from("connections")
    .insert({
      id: connectionId,
      user_id: actor.ownerId,
      account_id: accountId,
      kind: body.kind,
      label,
      secret_ciphertext: ciphertext,
      metadata: built.metadata,
    })
    .select("id,account_id,kind,label,priority,metadata,status,status_message,expires_at,last_checked_at")
    .single();
  if (error) return serverError(dbErrorMessage(error));
  const { audit } = await import("@/lib/audit");
  await audit(admin, {
    userId: auth.userId,
    action: "connection.created",
    target: connectionId,
    detail: { kind: body.kind, label, account_id: accountId },
  });
  return NextResponse.json({ connection: data }, { status: 201 });
}

export async function DELETE(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const id = new URL(request.url).searchParams.get("id");
  if (!id) return badRequest("id query parameter is required");
  // ownership check with the user client, then delete with the service role
  const { data, error: checkError } = await auth.db
    .from("connections")
    .select("id")
    .eq("id", id)
    .maybeSingle();
  if (checkError) return serverError(checkError.message);
  if (!data) return badRequest("connection not found for this user");
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { error } = await admin.from("connections").delete().eq("id", id);
  if (error) return serverError(dbErrorMessage(error));
  return NextResponse.json({ ok: true });
}
