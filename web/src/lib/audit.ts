/** Append-only audit trail for sensitive actions (service role writes).
 *  Never log secret material — target ids and coarse details only. SERVER ONLY. */
import type { SupabaseClient } from "@supabase/supabase-js";

export type AuditAction =
  | "connection.created"
  | "connection.deleted"
  | "connection.oauth"
  | "team.invited"
  | "team.removed"
  | "video.deleted"
  | "video.updated"
  | "billing.checkout"
  | "account.deleted";

export async function audit(
  admin: SupabaseClient,
  values: { userId: string; action: AuditAction; target?: string; detail?: Record<string, unknown> },
): Promise<void> {
  // best effort: an audit failure must not break the user-facing action
  try {
    await admin.from("audit_log").insert({
      user_id: values.userId,
      action: values.action,
      target: (values.target ?? "").slice(0, 200),
      detail: values.detail ?? {},
    });
  } catch (error) {
    console.error("audit log write failed:", error instanceof Error ? error.message : error);
  }
}
