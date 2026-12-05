import { serverError } from "@/lib/api";
import { stripeConfig, verifyStripeSignature } from "@/lib/stripe";

export const dynamic = "force-dynamic";

interface SubscriptionObject {
  id: string;
  customer: string;
  status: string;
  metadata?: Record<string, string>;
  items?: { data?: { price?: { id?: string } }[] };
}

/** POST: Stripe webhook. Verifies the signature, then syncs org billing state.
 *  Configured with STRIPE_WEBHOOK_SECRET; events: checkout.session.completed,
 *  customer.subscription.updated, customer.subscription.deleted. */
export async function POST(request: Request) {
  const config = stripeConfig();
  if (!config?.webhookSecret) {
    return serverError("webhook secret not configured (set STRIPE_WEBHOOK_SECRET)");
  }
  const payload = await request.text();
  const event = verifyStripeSignature(
    payload,
    request.headers.get("stripe-signature"),
    config.webhookSecret,
  );
  if (!event) {
    return Response.json({ error: "invalid signature" }, { status: 400 });
  }

  const admin = await import("@/lib/supabase/admin").then((m) => m.supabaseAdmin());
  const object = event.data?.object ?? {};

  try {
    if (event.type === "checkout.session.completed") {
      const session = object as {
        client_reference_id?: string;
        customer?: string;
        subscription?: string;
        metadata?: Record<string, string>;
      };
      const orgId = session.client_reference_id ?? session.metadata?.org_id;
      if (!orgId) return Response.json({ received: true, note: "no org reference" });
      const plan = session.metadata?.plan;
      await admin
        .from("organizations")
        .update({
          ...(plan ? { plan } : {}),
          stripe_customer_id: session.customer ?? null,
          stripe_subscription_id: session.subscription ?? null,
          subscription_status: "active",
        })
        .eq("id", orgId);
      return Response.json({ received: true });
    }

    if (event.type === "customer.subscription.updated" || event.type === "customer.subscription.deleted") {
      const subscription = object as unknown as SubscriptionObject;
      const priceId = subscription.items?.data?.[0]?.price?.id;
      const plan =
        priceId === config.prices.pro ? "pro" :
        priceId === config.prices.business ? "business" :
        undefined;
      const values: Record<string, unknown> = {
        subscription_status: subscription.status,
        ...(plan ? { plan } : {}),
        ...(event.type === "customer.subscription.deleted"
          ? { plan: "free", stripe_subscription_id: null }
          : {}),
      };
      // match on subscription id, falling back to the customer
      const { data: bySubscription } = await admin
        .from("organizations")
        .select("id")
        .eq("stripe_subscription_id", subscription.id)
        .maybeSingle();
      if (bySubscription?.id) {
        await admin.from("organizations").update(values).eq("id", bySubscription.id);
      } else if (subscription.customer) {
        await admin
          .from("organizations")
          .update(values)
          .eq("stripe_customer_id", subscription.customer);
      }
      return Response.json({ received: true });
    }

    return Response.json({ received: true, note: `ignored ${event.type}` });
  } catch (error) {
    return serverError(error instanceof Error ? error.message : "webhook handling failed");
  }
}
