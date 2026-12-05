import { NextResponse } from "next/server";
import { badRequest, requireUser, unauthorized } from "@/lib/api";
import { appOrigin, oauthApps, signState, stateCookie } from "@/lib/oauth";

export const dynamic = "force-dynamic";

const GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth";
const SCOPES = [
  "https://www.googleapis.com/auth/youtube.upload",
  "https://www.googleapis.com/auth/youtube.readonly",
].join(" ");

/** GET: start the Google OAuth flow for one brand; lands back on /api/oauth/google/callback. */
export async function GET(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const app = oauthApps().google;
  if (!app) {
    return badRequest(
      "Google OAuth is not configured (set GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)",
    );
  }
  const origin = appOrigin(request);
  const accountId = new URL(request.url).searchParams.get("account");
  if (!accountId) return badRequest("a brand is required: YouTube connections belong to a brand");
  // ownership check with the user-scoped client before anything else happens
  const { data: account } = await auth.db
    .from("accounts")
    .select("id")
    .eq("id", accountId)
    .maybeSingle();
  if (!account) return badRequest("unknown brand for this user");

  const state = signState({ p: "google", u: auth.userId, a: accountId });
  const params = new URLSearchParams({
    client_id: app.clientId,
    redirect_uri: `${origin}/api/oauth/google/callback`,
    response_type: "code",
    scope: SCOPES,
    access_type: "offline", // we need a refresh token
    prompt: "consent", // guarantees a refresh token even on repeat connects
    include_granted_scopes: "true",
    state,
  });
  const response = NextResponse.redirect(`${GOOGLE_AUTH}?${params}`, 302);
  response.headers.append("Set-Cookie", stateCookie(state, origin));
  return response;
}
