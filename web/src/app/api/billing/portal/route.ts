import { badRequest, requireUser, resolveActor, serverError, unauthorized } from "@/lib/api";
import { createPortalSession, stripeConfig } from "@/lib/stripe";

export const dynamic = "force-dynamic";

/** POST: open the Stripe billing portal for the acting organization. */
export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const config = stripeConfig();
  if (!config) return serverError("Stripe is not configured (set STRIPE_SECRET_KEY)");

  const actor = await resolveActor(auth);
  if (!actor.orgId) return serverError("no organization found for this user");
  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { data: org } = await admin
    .from("organizations")
    .select("stripe_customer_id")
    .eq("id", actor.orgId)
    .maybeSingle<{ stripe_customer_id: string | null }>();
  if (!org?.stripe_customer_id) {
    return badRequest("no subscription yet — upgrade first to open the billing portal");
  }
  try {
    const origin = process.env.NEXT_PUBLIC_APP_URL?.trim()?.replace(/\/+$/, "") ?? new URL(request.url).origin;
    const url = await createPortalSession(config.secretKey, org.stripe_customer_id, origin);
    return Response.json({ url });
  } catch (error) {
    return serverError(error instanceof Error ? error.message : "Stripe request failed");
  }
}
