import { NextResponse } from "next/server";
import { supabaseServer } from "@/lib/supabase/server";
import { supabaseAdmin } from "@/lib/supabase/admin";
import type { SupabaseClient, User } from "@supabase/supabase-js";

export interface AuthedContext {
  userId: string;
  user: User;
  db: SupabaseClient;
}

/** Resolve the signed-in user or null. */
export async function requireUser(): Promise<AuthedContext | null> {
  const db = await supabaseServer();
  const {
    data: { user },
  } = await db.auth.getUser();
  if (!user) return null;
  return { userId: user.id, user, db };
}

export function unauthorized() {
  return NextResponse.json({ error: "not signed in" }, { status: 401 });
}

export function badRequest(message: string) {
  return NextResponse.json({ error: message }, { status: 400 });
}

export function serverError(message: string) {
  return NextResponse.json({ error: message }, { status: 500 });
}

/**
 * Admin client guarded by an ownership check: the caller must prove, with the
 * user-scoped client, that the row belongs to them before the service role touches it.
 */
export async function withAdminFor(
  check: (db: SupabaseClient) => Promise<boolean>,
): Promise<SupabaseClient | null> {
  const ok = await check(await supabaseServer());
  if (!ok) return null;
  return supabaseAdmin();
}
