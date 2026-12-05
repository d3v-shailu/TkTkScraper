import { badRequest, requireUser, resolveActor, serverError, unauthorized } from "@/lib/api";
import type { PlanId } from "@/lib/billing";
import { PAID_PLANS } from "@/lib/billing";
import {
  createCheckoutSession,
  ensureCustomer,
  priceIdForPlan,
  stripeConfig,
} from "@/lib/stripe";

export const dynamic = "force-dynamic";

/** POST {plan}: start a Stripe Checkout subscription for the acting organization. */
export async function POST(request: Request) {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const body = (await request.json().catch(() => null)) as { plan?: unknown } | null;
  const plan = String(body?.plan ?? "") as PlanId;
  if (!PAID_PLANS.includes(plan)) return badRequest("plan must be 'pro' or 'business'");

  const config = stripeConfig();
  const priceId = config ? priceIdForPlan(config, plan) : undefined;
  if (!config || !priceId) {
    return serverError(
      `Stripe is not configured for the ${plan} plan — set STRIPE_SECRET_KEY and STRIPE_PRICE_${plan.toUpperCase()}`,
    );
  }

  const actor = await resolveActor(auth);
  if (!actor.orgId) return serverError("no organization found for this user");

  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const { data: org } = await admin
    .from("organizations")
    .select("id,stripe_customer_id,owner_user_id")
    .eq("id", actor.orgId)
    .maybeSingle<{ id: string; stripe_customer_id: string | null; owner_user_id: string }>();
  if (!org) return serverError("organization not found");

  try {
    let customerId = org.stripe_customer_id;
    if (!customerId) {
      const { data: owner } = await admin.auth.admin.getUserById(org.owner_user_id);
      const email = (owner?.user as { email?: string } | null)?.email ?? null;
      customerId = await ensureCustomer(config.secretKey, org.id, email);
      await admin.from("organizations").update({ stripe_customer_id: customerId }).eq("id", org.id);
    }
    const origin = process.env.NEXT_PUBLIC_APP_URL?.trim()?.replace(/\/+$/, "") ?? new URL(request.url).origin;
    const url = await createCheckoutSession({
      secretKey: config.secretKey,
      priceId,
      plan,
      orgId: org.id,
      customerId,
      origin,
    });
    return Response.json({ url });
  } catch (error) {
    return serverError(error instanceof Error ? error.message : "Stripe request failed");
  }
}
