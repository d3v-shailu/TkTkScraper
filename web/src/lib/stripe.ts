/** Minimal Stripe REST client (no SDK dependency) + webhook signature checks.
 *  SERVER ONLY: everything here needs STRIPE_SECRET_KEY. */
import { createHmac, timingSafeEqual } from "node:crypto";
import { serverEnv } from "./env";
import type { PlanId } from "./billing";

export interface StripeConfig {
  secretKey: string;
  webhookSecret: string | null;
  prices: Partial<Record<PlanId, string>>;
}

export function stripeConfig(): StripeConfig | null {
  const env = serverEnv();
  if (!env.STRIPE_SECRET_KEY) return null;
  return {
    secretKey: env.STRIPE_SECRET_KEY,
    webhookSecret: env.STRIPE_WEBHOOK_SECRET ?? null,
    prices: {
      pro: env.STRIPE_PRICE_PRO ?? undefined,
      business: env.STRIPE_PRICE_BUSINESS ?? undefined,
    },
  };
}

export function priceIdForPlan(config: StripeConfig, plan: PlanId): string | undefined {
  return config.prices[plan];
}

async function stripePost<T>(secretKey: string, path: string, form: URLSearchParams): Promise<T> {
  const response = await fetch(`https://api.stripe.com/v1${path}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${secretKey}`,
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: form.toString(),
    cache: "no-store",
  });
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown> & {
    error?: { message?: string };
  };
  if (!response.ok) {
    throw new Error(data.error?.message ?? `Stripe request failed (HTTP ${response.status})`);
  }
  return data as T;
}

export interface CheckoutInput {
  secretKey: string;
  priceId: string;
  plan: PlanId;
  orgId: string;
  customerId?: string | null;
  customerEmail?: string | null;
  origin: string;
}

/** Create a subscription Checkout session; returns the hosted checkout URL. */
export async function createCheckoutSession(input: CheckoutInput): Promise<string> {
  const form = new URLSearchParams({
    mode: "subscription",
    "line_items[0][price]": input.priceId,
    "line_items[0][quantity]": "1",
    success_url: `${input.origin}/dashboard/billing?checkout=success`,
    cancel_url: `${input.origin}/dashboard/billing?checkout=cancel`,
    client_reference_id: input.orgId,
    "metadata[org_id]": input.orgId,
    "metadata[plan]": input.plan,
    "subscription_data[metadata][org_id]": input.orgId,
    "subscription_data[metadata][plan]": input.plan,
  });
  if (input.customerId) form.set("customer", input.customerId);
  else if (input.customerEmail) form.set("customer_email", input.customerEmail);
  const session = await stripePost<{ url: string }>(
    input.secretKey,
    "/checkout/sessions",
    form,
  );
  if (!session.url) throw new Error("Stripe did not return a checkout URL");
  return session.url;
}

/** Create a billing portal session so customers can manage their subscription. */
export async function createPortalSession(
  secretKey: string,
  customerId: string,
  origin: string,
): Promise<string> {
  const form = new URLSearchParams({
    customer: customerId,
    return_url: `${origin}/dashboard/billing`,
  });
  const session = await stripePost<{ url: string }>(
    secretKey,
    "/billing_portal/sessions",
    form,
  );
  if (!session.url) throw new Error("Stripe did not return a portal URL");
  return session.url;
}

/** Create (once) and remember the Stripe customer for an organization. */
export async function ensureCustomer(
  secretKey: string,
  orgId: string,
  email: string | null,
): Promise<string> {
  const form = new URLSearchParams({ "metadata[org_id]": orgId });
  if (email) form.set("email", email);
  const customer = await stripePost<{ id: string }>(secretKey, "/customers", form);
  return customer.id;
}

// ------------------------------------------------------------- webhooks -----
interface StripeEvent {
  type: string;
  data: { object: Record<string, unknown> };
}

/** Verify a Stripe-Signature header (t=…,v1=…) against the raw body. */
export function verifyStripeSignature(
  payload: string,
  header: string | null,
  secret: string,
  toleranceSeconds = 300,
): StripeEvent | null {
  if (!header) return null;
  const parts = header.split(",").reduce<Record<string, string[]>>((acc, part) => {
    const [key, value] = part.split("=");
    if (key && value) (acc[key.trim()] ??= []).push(value.trim());
    return acc;
  }, {});
  const timestamp = parts["t"]?.[0];
  const signatures = parts["v1"] ?? [];
  if (!timestamp || signatures.length === 0) return null;
  const age = Math.abs(Date.now() / 1000 - Number(timestamp));
  if (!Number.isFinite(age) || age > toleranceSeconds) return null;
  const expected = createHmac("sha256", secret).update(`${timestamp}.${payload}`).digest("hex");
  const expectedBuf = Buffer.from(expected, "hex");
  for (const signature of signatures) {
    const given = Buffer.from(signature, "hex");
    if (given.length === expectedBuf.length && timingSafeEqual(given, expectedBuf)) {
      try {
        return JSON.parse(payload) as StripeEvent;
      } catch {
        return null;
      }
    }
  }
  return null;
}
