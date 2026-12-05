import { NextResponse } from "next/server";
import { requireUser } from "@/lib/api";
import {
  appOrigin,
  doneRedirect,
  oauthApps,
  readStateCookie,
  upsertOAuthConnection,
  verifyState,
} from "@/lib/oauth";

export const dynamic = "force-dynamic";

const TOKEN_URL = "https://oauth2.googleapis.com/token";
const CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true";

interface GoogleTokenResponse {
  access_token?: string;
  refresh_token?: string;
  error?: string;
  error_description?: string;
}

/** GET: Google redirects here with the code; exchange, fetch the channel title, store. */
export async function GET(request: Request) {
  const origin = appOrigin(request);
  const url = new URL(request.url);
  const providerError = url.searchParams.get("error");
  if (providerError) {
    return doneRedirect(origin, "oauth=error", `Google said: ${providerError}`);
  }
  const code = url.searchParams.get("code");
  const state = verifyState(readStateCookie(request), "google");
  if (!code || !state) {
    return doneRedirect(origin, "oauth=error", "missing or expired OAuth state - try again");
  }
  const auth = await requireUser();
  if (!auth || auth.userId !== state.u) {
    return doneRedirect(origin, "oauth=error", "sign in as the user that started the connection");
  }
  const app = oauthApps().google;
  if (!app) return doneRedirect(origin, "oauth=error", "Google OAuth is not configured");

  const body = new URLSearchParams({
    code,
    client_id: app.clientId,
    client_secret: app.clientSecret,
    redirect_uri: `${origin}/api/oauth/google/callback`,
    grant_type: "authorization_code",
  });
  let token: GoogleTokenResponse;
  try {
    const response = await fetch(TOKEN_URL, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
      cache: "no-store",
    });
    token = (await response.json()) as GoogleTokenResponse;
    if (!response.ok) {
      return doneRedirect(
        origin, "oauth=error",
        token.error_description ?? token.error ?? `token exchange failed (HTTP ${response.status})`,
      );
    }
  } catch {
    return doneRedirect(origin, "oauth=error", "could not reach the Google token endpoint");
  }
  if (!token.refresh_token) {
    return doneRedirect(
      origin, "oauth=error",
      "Google did not return a refresh token - revoke the app at myaccount.google.com/permissions and connect again",
    );
  }

  let channelTitle = "";
  try {
    const response = await fetch(CHANNELS_URL, {
      headers: { Authorization: `Bearer ${token.access_token}` },
      cache: "no-store",
    });
    if (response.ok) {
      const data = (await response.json()) as {
        items?: { snippet?: { title?: string } }[];
      };
      channelTitle = data.items?.[0]?.snippet?.title ?? "";
    }
  } catch {
    // the title is cosmetic; never fail the connection over it
  }

  const result = await upsertOAuthConnection(
    await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin()),
    {
      userId: auth.userId,
      accountId: state.a,
      kind: "youtube",
      label: "oauth",
      secret: JSON.stringify({
        refresh_token: token.refresh_token,
        client_id: app.clientId,
        client_secret: app.clientSecret,
      }),
      metadata: channelTitle ? { channel_title: channelTitle } : {},
      expiresAt: null, // refresh tokens do not expire unless revoked
    },
  );
  if (!result.ok) return doneRedirect(origin, "oauth=error", result.error);
  return doneRedirect(origin, "connected=youtube");
}
