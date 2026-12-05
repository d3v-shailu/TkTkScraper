import { requireUser, unauthorized } from "@/lib/api";
import { oauthApps } from "@/lib/oauth";

export const dynamic = "force-dynamic";

/** GET: which OAuth providers are configured, so the dashboard can show the buttons. */
export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const apps = oauthApps();
  return Response.json({
    google: Boolean(apps.google),
    meta: Boolean(apps.meta),
  });
}
