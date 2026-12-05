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

const GRAPH = "https://graph.facebook.com/v21.0";
/** Meta long-lived user tokens last about 60 days; flag expiry a bit earlier. */
const EXPIRY_DAYS = 55;
const MAX_PAGES = 5;

interface PageRow {
  id: string;
  name?: string;
  access_token?: string;
  instagram_business_account?: { id: string; username?: string };
}

async function graphGet<T>(path: string, params: Record<string, string>): Promise<T | null> {
  const response = await fetch(`${GRAPH}${path}?${new URLSearchParams(params)}`, {
    cache: "no-store",
  });
  if (!response.ok) return null;
  return (await response.json()) as T;
}

/** GET: Meta redirects here; exchange the code, list pages, store facebook + instagram rows. */
export async function GET(request: Request) {
  const origin = appOrigin(request);
  const url = new URL(request.url);
  const providerError =
    url.searchParams.get("error_code") ?? url.searchParams.get("error_description");
  if (providerError) {
    return doneRedirect(origin, "oauth=error", `Meta said: ${providerError}`);
  }
  const code = url.searchParams.get("code");
  const state = verifyState(readStateCookie(request), "meta");
  if (!code || !state) {
    return doneRedirect(origin, "oauth=error", "missing or expired OAuth state - try again");
  }
  const auth = await requireUser();
  if (!auth || auth.userId !== state.u) {
    return doneRedirect(origin, "oauth=error", "sign in as the user that started the connection");
  }
  const app = oauthApps().meta;
  if (!app) return doneRedirect(origin, "oauth=error", "Meta OAuth is not configured");
  if (!state.a) return doneRedirect(origin, "oauth=error", "no brand was selected");

  const expiresAt = new Date(Date.now() + EXPIRY_DAYS * 24 * 60 * 60 * 1000).toISOString();

  // 1) code -> short-lived user token
  const shortToken = await graphGet<{ access_token?: string }>("/oauth/access_token", {
    client_id: app.clientId,
    client_secret: app.clientSecret,
    redirect_uri: `${origin}/api/oauth/meta/callback`,
    code,
  }).catch(() => null);
  if (!shortToken?.access_token) {
    return doneRedirect(origin, "oauth=error", "could not exchange the code for a Meta token");
  }

  // 2) short-lived -> long-lived user token (~60 days)
  const longToken = await graphGet<{ access_token?: string; expires_in?: number }>(
    "/oauth/access_token",
    {
      grant_type: "fb_exchange_token",
      client_id: app.clientId,
      client_secret: app.clientSecret,
      fb_exchange_token: shortToken.access_token,
    },
  ).catch(() => null);
  const userToken = longToken?.access_token ?? shortToken.access_token;

  // 2) list the pages (with page tokens) and their linked Instagram accounts
  const pages = await graphGet<{ data?: PageRow[] }>("/me/accounts", {
    fields: "id,name,access_token,instagram_business_account{id,username}",
    access_token: userToken,
    limit: "20",
  }).catch(() => null);
  const rows = (pages?.data ?? []).filter((p) => p.id && p.access_token).slice(0, MAX_PAGES);
  if (rows.length === 0) {
    return doneRedirect(
      origin, "oauth=error",
      "no Facebook pages are visible to this login - grant the pages_show_list permission and try again",
    );
  }

  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const failures: string[] = [];
  let stored = 0;
  for (const page of rows) {
    const label = (page.name ?? "page").trim().slice(0, 60) || "page";
    const facebook = await upsertOAuthConnection(admin, {
      userId: auth.userId,
      accountId: state.a,
      kind: "facebook",
      label,
      secret: JSON.stringify({ access_token: page.access_token! }),
      metadata: { page_id: page.id },
      expiresAt,
    });
    if (facebook.ok) stored += 1;
    else failures.push(`facebook/${label}: ${facebook.error}`);

    const ig = page.instagram_business_account;
    if (ig?.id) {
      const instagram = await upsertOAuthConnection(admin, {
        userId: auth.userId,
        accountId: state.a,
        kind: "instagram",
        label,
        secret: JSON.stringify({ access_token: page.access_token! }),
        metadata: ig.username
          ? { ig_user_id: ig.id, ig_username: ig.username }
          : { ig_user_id: ig.id },
        expiresAt,
      });
      if (instagram.ok) stored += 1;
      else failures.push(`instagram/${label}: ${instagram.error}`);
    }
  }
  if (stored === 0) {
    return doneRedirect(origin, "oauth=error", failures.join("; ").slice(0, 120));
  }
  return doneRedirect(origin, `connected=meta&stored=${stored}`);
}
