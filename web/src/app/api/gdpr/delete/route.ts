import { badRequest, requireUser, serverError, unauthorized } from "@/lib/api";

export const dynamic = "force-dynamic";

/** DELETE {confirm: "DELETE"}: self-serve account deletion (GDPR right to erasure).
 *  Every row references auth.users with ON DELETE CASCADE, so deleting the auth
 *  user wipes all data; owned storage uploads are removed best-effort. */
export async function DELETE(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as { confirm?: unknown } | null;
  if (body?.confirm !== "DELETE") {
    return badRequest('type "DELETE" to confirm account deletion');
  }
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());

  // best-effort storage cleanup for self-uploads and temp files
  try {
    const { data: objects } = await admin.storage.from("videos").list(auth.userId, { limit: 1000 });
    const names = (objects ?? []).map((o) => `${auth.userId}/${o.name}`);
    if (names.length > 0) {
      await admin.storage.from("videos").remove(names);
    }
  } catch {
    // storage cleanup is best effort; the DB cascade is the source of truth
  }

  const { error } = await admin.auth.admin.deleteUser(auth.userId);
  if (error) return serverError(error.message);
  return Response.json({ ok: true });
}
