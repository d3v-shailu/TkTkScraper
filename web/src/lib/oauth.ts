/** Shared plumbing for the "Connect with Google / Meta" OAuth flows.
 *  SERVER ONLY: signs CSRF state with the encryption key and writes the
 *  encrypted connection rows via the service role. */
import { createHmac, randomUUID, randomBytes, timingSafeEqual } from "node:crypto";
import { NextResponse } from "next/server";
import type { SupabaseClient } from "@supabase/supabase-js";
import { buildCipher, sealSecret } from "./cipher";
import { serverEnv } from "./env";

const STATE_COOKIE = "reelflow_oauth";
const STATE_MAX_AGE_SECONDS = 600;

export type OAuthProvider = "google" | "meta";

export interface OAuthApp {
  clientId: string;
  clientSecret: string;
}

export interface OAuthApps {
  google: OAuthApp | null;
  meta: OAuthApp | null;
}

export function oauthApps(): OAuthApps {
  const env = serverEnv();
  const google =
    env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET
      ? { clientId: env.GOOGLE_CLIENT_ID, clientSecret: env.GOOGLE_CLIENT_SECRET }
      : null;
  const meta =
    env.META_APP_ID && env.META_APP_SECRET
      ? { clientId: env.META_APP_ID, clientSecret: env.META_APP_SECRET }
      : null;
  return { google, meta };
}

/** Public origin of this deployment (used as the OAuth redirect_uri). */
export function appOrigin(request: Request): string {
  const configured = process.env.NEXT_PUBLIC_APP_URL?.trim();
  if (configured) return configured.replace(/\/+$/, "");
  return new URL(request.url).origin;
}

// ---------------------------------------------------------------- state -----
interface StatePayload {
  p: OAuthProvider;
  u: string; // user id
  a: string | null; // brand (account) id
  n: string; // nonce
  t: number; // issued at (ms)
}

function stateKey(): string {
  return serverEnv().ENCRYPTION_KEY;
}

export function signState(payload: Omit<StatePayload, "n" | "t">): string {
  const full: StatePayload = { ...payload, n: randomBytes(16).toString("hex"), t: Date.now() };
  const body = Buffer.from(JSON.stringify(full)).toString("base64url");
  const mac = createHmac("sha256", stateKey()).update(body).digest("base64url");
  return `${body}.${mac}`;
}

export function verifyState(
  state: string | null | undefined,
  provider: OAuthProvider,
): StatePayload | null {
  if (!state || !state.includes(".")) return null;
  const parts = state.split(".");
  if (parts.length !== 2) return null;
  const [body, mac] = parts as [string, string];
  const expected = createHmac("sha256", stateKey()).update(body).digest("base64url");
  const a = Buffer.from(mac);
  const b = Buffer.from(expected);
  if (a.length !== b.length || !timingSafeEqual(a, b)) return null;
  try {
    const payload = JSON.parse(Buffer.from(body, "base64url").toString()) as StatePayload;
    if (payload.p !== provider) return null;
    if (Date.now() - payload.t > STATE_MAX_AGE_SECONDS * 1000) return null;
    return payload;
  } catch {
    return null;
  }
}

export function stateCookie(state: string, origin: string): string {
  const insecure = /localhost|127\.0\.0\.1/.test(origin);
  return `${STATE_COOKIE}=${state}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${STATE_MAX_AGE_SECONDS}${insecure ? "" : "; Secure"}`;
}

export function clearedStateCookie(origin: string): string {
  const insecure = /localhost|127\.0\.0\.1/.test(origin);
  return `${STATE_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${insecure ? "" : "; Secure"}`;
}

export function readStateCookie(request: Request): string | null {
  const header = request.headers.get("cookie") ?? "";
  for (const part of header.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === STATE_COOKIE) return rest.join("=");
  }
  return null;
}

/** 302 to the dashboard connections page with a success/error flag, state cookie cleared. */
export function doneRedirect(origin: string, outcome: string, detail?: string): Response {
  const url = new URL(`/dashboard/connections?${outcome}`, origin);
  if (detail) url.searchParams.set("detail", detail.slice(0, 120));
  const response = NextResponse.redirect(url.toString(), 302);
  response.headers.append("Set-Cookie", clearedStateCookie(origin));
  return response;
}

// ------------------------------------------------------------- connection ----
export interface UpsertConnection {
  userId: string;
  accountId: string | null;
  kind: string;
  label: string;
  secret: string;
  metadata: Record<string, string>;
  /** ISO timestamp hint for token expiry, or null. */
  expiresAt: string | null;
}

/** Insert the OAuth connection, or refresh the secret of the existing row. */
export async function upsertOAuthConnection(
  admin: SupabaseClient,
  connection: UpsertConnection,
): Promise<{ ok: true } | { ok: false; error: string }> {
  const { data: existing } = await admin
    .from("connections")
    .select("id")
    .match({
      user_id: connection.userId,
      kind: connection.kind,
      label: connection.label,
      ...(connection.accountId ? { account_id: connection.accountId } : {}),
    })
    .maybeSingle();

  const connectionId = existing?.id ?? randomUUID();
  const ciphertext = sealSecret(buildCipher(), connectionId, connection.secret);

  const row = {
    id: connectionId,
    user_id: connection.userId,
    account_id: connection.accountId,
    kind: connection.kind,
    label: connection.label,
    secret_ciphertext: ciphertext,
    metadata: connection.metadata,
    status: "connected",
    status_message: null,
    expires_at: connection.expiresAt,
  };

  if (existing?.id) {
    const { error } = await admin
      .from("connections")
      .update(row)
      .eq("id", connectionId);
    if (error) return { ok: false, error: error.message };
    return { ok: true };
  }
  const { error } = await admin.from("connections").insert(row);
  if (error) return { ok: false, error: error.message };
  return { ok: true };
}
