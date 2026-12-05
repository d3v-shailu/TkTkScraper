"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, CircleAlert, HelpCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/controls";
import { ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";

interface StatusData {
  web: string;
  database: string;
  worker_seen_seconds: number | null;
  schema_version: string | null;
  checked_at: string;
}

function Dot({ ok }: { ok: boolean | null }) {
  if (ok === null) return <HelpCircle size={14} className="text-muted" aria-hidden />;
  return ok ? (
    <CheckCircle2 size={14} className="text-ok" aria-hidden />
  ) : (
    <CircleAlert size={14} className="text-err" aria-hidden />
  );
}

export default function StatusPage() {
  const [data, setData] = useState<StatusData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const check = async () => {
      try {
        const res = await fetch("/api/status", { cache: "no-store" });
        setData((await res.json()) as StatusData);
      } catch {
        setError("status check failed");
      }
    };
    void check();
    const timer = setInterval(check, 30_000);
    return () => clearInterval(timer);
  }, []);

  const workerOk = data?.worker_seen_seconds === null ? null : (data?.worker_seen_seconds ?? 9999) < 600;

  return (
    <div className="mx-auto max-w-xl px-4 py-14">
      <PageHeader title="ReelFlow status" subtitle="Live service health. Refreshes every 30 seconds." />
      <ErrorNote>{error}</ErrorNote>
      {!data ? (
        <Spinner />
      ) : (
        <FadeIn>
          <Card className="glass-strong space-y-3">
            <CardTitle>Components</CardTitle>
            <ul className="space-y-2 text-sm">
              <li className="flex items-center justify-between">
                <span className="flex items-center gap-2"><Dot ok={true} /> Dashboard & API</span>
                <Badge tone="ok">{data.web}</Badge>
              </li>
              <li className="flex items-center justify-between">
                <span className="flex items-center gap-2"><Dot ok={data.database === "ok"} /> Database</span>
                <Badge tone={data.database === "ok" ? "ok" : "err"}>{data.database}</Badge>
              </li>
              <li className="flex items-center justify-between">
                <span className="flex items-center gap-2">
                  <Dot ok={workerOk} /> Publishing worker
                </span>
                <Badge tone={workerOk === null ? "neutral" : workerOk ? "ok" : "err"}>
                  {data.worker_seen_seconds === null
                    ? "never seen"
                    : `seen ${Math.round(data.worker_seen_seconds / 60)} min ago`}
                </Badge>
              </li>
            </ul>
            <p className="text-[11px] text-muted">
              Schema version {data.schema_version ?? "—"} · checked {new Date(data.checked_at).toLocaleTimeString()} ·{" "}
              <Link href="/" className="text-accent hover:underline">
                back to ReelFlow
              </Link>
            </p>
          </Card>
        </FadeIn>
      )}
    </div>
  );
}
