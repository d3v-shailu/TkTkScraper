"use client";

import { useState } from "react";
import { Film, RotateCcw, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge, StatusChip } from "@/components/ui/badge";
import { Card } from "@/components/ui/controls";
import { EmptyState, ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { timeAgo, truncate } from "@/lib/format";
import { apiSend, useApi } from "@/lib/use-api";

interface Vps {
  status: string;
  platform: string;
  attempts: number;
  last_error: string | null;
  external_url: string | null;
}

interface VideoRow {
  id: string;
  account_id: string;
  title: string | null;
  description: string | null;
  video_url: string | null;
  queue_rank: number;
  created_at: string;
  video_platform_status: Vps[] | null;
}

const PLATFORM_ORDER = ["youtube", "instagram", "facebook"];

export default function QueuePage() {
  const { data, error, loading, refetch, setError } = useApi<{ videos: VideoRow[] }>("/api/queue");
  const [busy, setBusy] = useState(false);

  async function retry(accountId: string) {
    setBusy(true);
    setError("");
    try {
      await apiSend("/api/queue", "POST", { account_id: accountId });
      await refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Spinner />;
  if (error) return <ErrorNote>{error}</ErrorNote>;

  const videos = data?.videos ?? [];
  return (
    <div>
      <PageHeader
        title="Queue"
        subtitle="Videos in upload order, oldest rank first."
        actions={
          <span className="glass-chip inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs text-muted">
            <Film size={12} className="text-accent" />
            {videos.length} video{videos.length === 1 ? "" : "s"}
          </span>
        }
      />
      {videos.length === 0 ? (
        <EmptyState
          title="Queue is empty"
          hint="The worker fills this from your TikTok profiles. Make sure a profile is active and the worker is running."
        />
      ) : (
        <div className="space-y-3">
          {videos.map((v, i) => {
            const failed = (v.video_platform_status ?? []).some((s) => s.status === "failed");
            const accountId = v.account_id;
            return (
              <FadeIn key={v.id} delay={Math.min(i * 0.03, 0.3)}>
                <Card className="glass-hover flex flex-col gap-2">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{v.title || "(untitled)"}</p>
                      {v.description ? (
                        <p className="mt-0.5 truncate text-xs text-muted">{v.description}</p>
                      ) : (
                        <p className="mt-0.5 flex items-center gap-1 text-xs text-warn">
                        <TriangleAlert size={11} /> no AI description yet
                      </p>
                      )}
                    </div>
                    <span className="glass-chip shrink-0 rounded-full px-2.5 py-0.5 text-[11px] text-muted">
                      #{i + 1} · {timeAgo(v.created_at)}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {(v.video_platform_status ?? [])
                      .sort((a, b) => PLATFORM_ORDER.indexOf(a.platform) - PLATFORM_ORDER.indexOf(b.platform))
                      .map((s) => (
                        <span key={s.platform} className="flex items-center gap-1">
                          <Badge tone="neutral">{s.platform}</Badge>
                          <StatusChip status={s.status} />
                          {s.attempts > 1 ? (
                            <span className="text-[10px] text-muted">×{s.attempts}</span>
                          ) : null}
                          {s.external_url ? (
                            <a
                              href={s.external_url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-[11px] text-accent hover:underline"
                            >
                              open
                            </a>
                          ) : null}
                        </span>
                      ))}
                  </div>
                  {(v.video_platform_status ?? []).some((s) => s.last_error) ? (
                    <p className="text-[11px] text-err/90">
                      {truncate(
                        (v.video_platform_status ?? []).find((s) => s.last_error)?.last_error ?? "",
                        140,
                      )}
                    </p>
                  ) : null}
                  {failed ? (
                    <div>
                      <Button
                        size="sm"
                        variant="subtle"
                        disabled={busy}
                        onClick={() => void retry(accountId)}
                      >
                        <RotateCcw size={13} />
                        Retry failed for this video&apos;s account
                      </Button>
                    </div>
                  ) : null}
                </Card>
              </FadeIn>
            );
          })}
        </div>
      )}
    </div>
  );
}
