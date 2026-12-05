import { NextResponse } from "next/server";
import { badRequest, requireUser, unauthorized } from "@/lib/api";
import { appOrigin, oauthApps, signState, stateCookie } from "@/lib/oauth";

export const dynamic = "force-dynamic";

const META_DIALOG = "https://www.facebook.com/v21.0/dialog/oauth";
const SCOPES = [
  "pages_show_list",
  "pages_read_engagement",
  "pages_manage_posts",
  "instagram_basic",
  "instagram_content_publish",
].join(",");

/** GET: start the Meta OAuth flow for one brand; lands back on /api/oauth/meta/callback. */
export async function GET(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const app = oauthApps().meta;
  if (!app) {
    return badRequest("Meta OAuth is not configured (set META_APP_ID / META_APP_SECRET)");
  }
  const origin = appOrigin(request);
  const accountId = new URL(request.url).searchParams.get("account");
  if (!accountId) return badRequest("a brand is required: platform connections belong to a brand");
  const { data: account } = await auth.db
    .from("accounts")
    .select("id")
    .eq("id", accountId)
    .maybeSingle();
  if (!account) return badRequest("unknown brand for this user");

  const state = signState({ p: "meta", u: auth.userId, a: accountId });
  const params = new URLSearchParams({
    client_id: app.clientId,
    redirect_uri: `${origin}/api/oauth/meta/callback`,
    response_type: "code",
    scope: SCOPES,
    state,
  });
  const response = NextResponse.redirect(`${META_DIALOG}?${params}`, 302);
  response.headers.append("Set-Cookie", stateCookie(state, origin));
  return response;
}
