"use client";

import Link from "next/link";
import {
  Activity,
  CheckCircle2,
  Film,
  Heart,
  Link2,
  Send,
  ShieldAlert,
  Store,
  TrendingUp,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/controls";
import { ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { pct, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/use-api";

interface OverviewData {
  stats: {
    accounts: number;
    paused: number;
    queued: number;
    uploaded: number;
    failed: number;
    uploaded_today: number;
    success_rate: number | null;
  };
  metrics: { views: number; likes: number; comments: number; shares: number } | null;
  recent_runs: { status: string; uploaded: number; failed: number; skipped: number; started_at: string }[];
  worker_last_seen: string | null;
  logs: { id: string; level: string; source: string; message: string; created_at: string }[];
  connections: { id: string; kind: string; label: string; status: string; account_id: string | null }[];
}

function Stat({
  label,
  value,
  tone,
  icon,
  delay = 0,
}: {
  label: string;
  value: string;
  tone?: string;
  icon: React.ReactNode;
  delay?: number;
}) {
  return (
    <FadeIn delay={delay}>
      <Card className="glass-hover flex items-center gap-3.5">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-accent/25 bg-accent/12 text-accent shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]">
          {icon}
        </span>
        <span className="flex min-w-0 flex-col gap-0.5">
          <span className="text-xs text-muted">{label}</span>
          <span className={`truncate text-2xl font-semibold tracking-tight ${tone ?? ""}`}>{value}</span>
        </span>
      </Card>
    </FadeIn>
  );
}

const CONNECTION_TONE: Record<string, "ok" | "err" | "warn"> = {
  connected: "ok",
  error: "err",
  expired: "warn",
  revoked: "err",
};

function compactNumber(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}k`;
  return String(value);
}

export default function OverviewPage() {
  const { data, error, loading } = useApi<OverviewData>("/api/overview");

  if (loading) return <Spinner />;
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return null;

  const s = data.stats;
  const workerMinutes = data.worker_last_seen
    ? Math.round((Date.now() - Date.parse(data.worker_last_seen)) / 60000)
    : null;
  const workerStale = workerMinutes === null || workerMinutes > 15;
  return (
    <div>
      <PageHeader title="Overview" subtitle="Everything at a glance." />
      {workerStale ? (
        <div className="mb-4 rounded-xl border border-warn/30 bg-warn/10 px-3 py-2 text-xs text-warn">
          {workerMinutes === null
            ? "No worker has reported in yet — is the worker container running?"
            : `The worker has not reported for ${workerMinutes} minute(s) — publishing is likely stalled.`}
        </div>
      ) : null}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Queued videos" value={String(s.queued)} icon={<Film size={17} />} delay={0.02} />
        <Stat label="Uploaded (24h)" value={String(s.uploaded_today)} tone="text-ok" icon={<CheckCircle2 size={17} />} delay={0.06} />
        <Stat
          label="Success rate"
          value={s.success_rate === null ? "—" : pct(Math.round(s.success_rate * 100), 100)}
          icon={<Activity size={17} />}
          delay={0.1}
        />
        <Stat label="Brands" value={`${s.accounts}${s.paused ? ` (${s.paused} paused)` : ""}`} icon={<Store size={17} />} delay={0.14} />
        <Stat label="Uploaded (all time)" value={String(s.uploaded)} icon={<Send size={17} />} delay={0.18} />
        <Stat label="Failed" value={String(s.failed)} tone={s.failed > 0 ? "text-err" : undefined} icon={<XCircle size={17} />} delay={0.22} />
        <Stat
          label="Views (last fetched)"
          value={data.metrics ? compactNumber(data.metrics.views) : "—"}
          tone="text-accent-2"
          icon={<TrendingUp size={17} />}
          delay={0.24}
        />
        <Stat
          label="Likes (last fetched)"
          value={data.metrics ? compactNumber(data.metrics.likes) : "—"}
          tone="text-accent-3"
          icon={<Heart size={17} />}
          delay={0.26}
        />
      </div>

      <div className="mt-6 grid gap-4 md:grid-cols-2">
        <FadeIn delay={0.26}>
          <Card className="h-full">
            <CardTitle className="flex items-center gap-2">
              <Link2 size={14} className="text-accent" /> Connections
            </CardTitle>
            <div className="mt-3 space-y-2">
              {data.connections.length === 0 ? (
                <p className="text-xs text-muted">
                  No connections yet — run{" "}
                  <Link href="/onboarding" className="text-accent hover:underline">
                    onboarding
                  </Link>
                  .
                </p>
              ) : (
                data.connections.map((c) => (
                  <div
                    key={c.id}
                    className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-white/[0.03] px-3 py-1.5 text-sm"
                  >
                    <span>
                      <span className="font-medium">{c.kind}</span>
                      <span className="ml-2 text-xs text-muted">{c.label}</span>
                    </span>
                    <Badge tone={CONNECTION_TONE[c.status] ?? "neutral"}>{c.status}</Badge>
                  </div>
                ))
              )}
            </div>
          </Card>
        </FadeIn>
        <FadeIn delay={0.3}>
          <Card className="h-full">
            <CardTitle className="flex items-center gap-2">
              <Send size={14} className="text-accent" /> Recent upload runs
            </CardTitle>
            <div className="mt-3 space-y-2 text-sm">
              {data.recent_runs.length === 0 ? (
                <p className="text-xs text-muted">No runs yet. The worker creates these.</p>
              ) : (
                data.recent_runs.map((r, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-white/[0.03] px-3 py-1.5"
                  >
                    <span className="text-xs text-muted">{timeAgo(r.started_at)}</span>
                    <span>
                      <Badge tone={r.status === "success" ? "ok" : r.status === "failed" ? "err" : "neutral"}>
                        {r.status}
                      </Badge>
                      <span className="ml-2 text-xs text-muted">
                        {r.uploaded}✓ {r.failed}✗ {r.skipped}→
                      </span>
                    </span>
                  </div>
                ))
              )}
            </div>
          </Card>
        </FadeIn>
      </div>

      <FadeIn delay={0.34}>
        <Card className="mt-4">
          <CardTitle className="flex items-center gap-2">
            <ShieldAlert size={14} className="text-accent" /> Latest activity
          </CardTitle>
          <div className="mt-3 space-y-1.5 text-sm">
            {data.logs.length === 0 ? (
              <p className="text-xs text-muted">Nothing logged yet.</p>
            ) : (
              data.logs.map((l) => (
                <div key={l.id} className="flex items-baseline gap-2">
                  <Badge tone={l.level === "error" ? "err" : l.level === "warn" ? "warn" : "neutral"}>
                    {l.level}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate text-xs">
                    <span className="text-muted">{l.source}</span> {l.message}
                  </span>
                  <span className="shrink-0 text-[11px] text-muted">{timeAgo(l.created_at)}</span>
                </div>
              ))
            )}
          </div>
        </Card>
      </FadeIn>
    </div>
  );
}
