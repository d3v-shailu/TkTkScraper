"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { CreditCard, Sparkles, TrendingUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/controls";
import { ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { planDisplay, type PlanId } from "@/lib/billing";
import { apiSend, useApi } from "@/lib/use-api";

interface BillingData {
  org: {
    name: string;
    plan: string;
    subscription_status: string;
    trial_ends_at: string | null;
    stripe_customer_id: string | null;
  } | null;
  limits: { plan: string; max_accounts: number; max_profiles: number; max_videos_per_day: number } | null;
  usage: { accounts: number; profiles: number; uploads_this_month: number };
  billing: { stripeConfigured: boolean; checkoutReady: boolean; portalReady: boolean };
}

function UsageBar({ label, value, max }: { label: string; value: number; max: number }) {
  const pctValue = Math.min(100, Math.round((value / Math.max(1, max)) * 100));
  return (
    <div>
      <div className="flex items-center justify-between text-[12px]">
        <span className="text-muted">{label}</span>
        <span className="font-medium">
          {value} / {max}
        </span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-white/10">
        <div
          className={`h-full rounded-full ${pctValue >= 100 ? "bg-err" : "bg-gradient-to-r from-accent to-accent-2"}`}
          style={{ width: `${pctValue}%` }}
        />
      </div>
    </div>
  );
}

export default function BillingPage() {
  const billing = useApi<BillingData>("/api/billing");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busyPlan, setBusyPlan] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("checkout") === "success") setNotice("Checkout complete — your plan activates within a minute.");
    if (params.get("checkout") === "cancel") setError("Checkout was cancelled — nothing was charged.");
    if (params.get("checkout")) window.history.replaceState({}, "", window.location.pathname);
  }, []);

  const data = billing.data;
  const plan = data?.limits?.plan ?? "free";
  const display = planDisplay(plan);
  const trialing = data?.org?.subscription_status === "trialing";

  async function upgrade(target: PlanId) {
    setError("");
    setBusyPlan(target);
    try {
      const result = await apiSend<{ url: string }>("/api/billing/checkout", "POST", { plan: target });
      window.location.href = result.url;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusyPlan(null);
    }
  }

  async function portal() {
    setError("");
    try {
      const result = await apiSend<{ url: string }>("/api/billing/portal", "POST", {});
      window.location.href = result.url;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (billing.loading) return <Spinner />;
  if (billing.error) return <ErrorNote>{billing.error}</ErrorNote>;
  if (!data) return null;

  return (
    <div>
      <PageHeader
        title="Billing"
        subtitle="Your plan, your usage this month, and where to upgrade."
      />
      {notice ? (
        <p className="mb-4 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-[12px] text-ok">{notice}</p>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
        <FadeIn>
          <Card className="glass-strong space-y-4">
            <CardTitle className="flex items-center gap-2">
              <CreditCard size={14} className="text-accent" /> Current plan
            </CardTitle>
            <div className="flex items-center justify-between">
              <div>
                <p className="text-lg font-semibold">{display.name}</p>
                <p className="text-[12px] text-muted">{display.price}</p>
              </div>
              {trialing ? (
                <Badge tone="ok">
                  trial · ends{" "}
                  {data.org?.trial_ends_at ? new Date(data.org.trial_ends_at).toLocaleDateString() : "—"}
                </Badge>
              ) : (
                <Badge tone={plan === "free" ? "neutral" : "ok"}>{data.org?.subscription_status ?? plan}</Badge>
              )}
            </div>
            <div className="space-y-2.5">
              <UsageBar label="Brands" value={data.usage.accounts} max={data.limits?.max_accounts ?? 1} />
              <UsageBar label="TikTok profiles" value={data.usage.profiles} max={data.limits?.max_profiles ?? 2} />
              <div className="flex items-center justify-between text-[12px]">
                <span className="text-muted">Videos uploaded this month</span>
                <span className="inline-flex items-center gap-1 font-medium">
                  <TrendingUp size={12} className="text-accent-2" />
                  {data.usage.uploads_this_month}
                </span>
              </div>
            </div>
            {data.billing.portalReady ? (
              <Button variant="subtle" className="w-full" onClick={() => void portal()}>
                Manage billing in Stripe
              </Button>
            ) : null}
            {!data.billing.stripeConfigured ? (
              <p className="text-[11px] leading-relaxed text-muted">
                Stripe is not configured on this deployment (STRIPE_SECRET_KEY etc.) — ask the operator for
                plan changes.
              </p>
            ) : null}
          </Card>
        </FadeIn>

        <div className="space-y-3">
          {(["pro", "business"] as PlanId[]).map((p, i) => {
            const info = planDisplay(p);
            const current = plan === p;
            return (
              <motion.div
                key={p}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(i * 0.06, 0.2) }}
              >
                <Card className="glass-hover flex items-start justify-between gap-3">
                  <div>
                    <p className="flex items-center gap-1.5 text-sm font-medium">
                      {p === "business" ? <Sparkles size={13} className="text-accent-2" /> : null}
                      {info.name}
                      {current ? <Badge tone="ok">current</Badge> : null}
                    </p>
                    <p className="mt-0.5 text-[12px] text-muted">
                      {info.price} · {info.blurb}
                    </p>
                  </div>
                  {!current && data.billing.checkoutReady ? (
                    <Button size="sm" disabled={busyPlan !== null} onClick={() => void upgrade(p)}>
                      {busyPlan === p ? "Redirecting…" : `Upgrade to ${info.name}`}
                    </Button>
                  ) : null}
                </Card>
              </motion.div>
            );
          })}
          <ErrorNote>{error}</ErrorNote>
        </div>
      </div>
    </div>
  );
}
