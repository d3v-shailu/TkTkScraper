import { NextResponse } from "next/server";
import { requireUser, resolveActor, serverError, unauthorized } from "@/lib/api";
import { stripeConfig } from "@/lib/stripe";

export const dynamic = "force-dynamic";

/** GET: plan, limits, usage and what billing actions are available. */
export async function GET() {
  const auth = await requireUser();
  if (!auth) return unauthorized();
  const actor = await resolveActor(auth);
  if (!actor.orgId) return serverError("no organization found for this user");

  const { data: limits, error: limitsError } = await auth.db
    .rpc("plan_limits_for_user", { p_user_id: actor.ownerId })
    .single<{ plan: string; max_accounts: number; max_profiles: number; max_videos_per_day: number }>();
  if (limitsError) return serverError(limitsError.message);

  const { data: org, error: orgError } = await auth.db
    .from("organizations")
    .select("name,plan,subscription_status,trial_ends_at,stripe_customer_id")
    .eq("id", actor.orgId)
    .maybeSingle();
  if (orgError) return serverError(orgError.message);

  const { data: usage, error: usageError } = await auth.db
    .from("org_usage")
    .select("accounts,profiles,uploads_this_month")
    .eq("org_id", actor.orgId)
    .maybeSingle<{ accounts: number; profiles: number; uploads_this_month: number }>();
  if (usageError) return serverError(usageError.message);

  const stripe = stripeConfig();
  return NextResponse.json({
    org: org ?? null,
    limits,
    usage: usage ?? { accounts: 0, profiles: 0, uploads_this_month: 0 },
    billing: {
      stripeConfigured: Boolean(stripe),
      checkoutReady: Boolean(stripe?.prices.pro && stripe?.prices.business),
      portalReady: Boolean(stripe && org?.stripe_customer_id),
    },
  });
}
