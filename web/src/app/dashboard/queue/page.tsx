"use client";

import { useRef, useState } from "react";
import { Film, Pencil, RotateCcw, Trash2, TriangleAlert, TrendingUp, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge, StatusChip } from "@/components/ui/badge";
import { Card, Field, Input, Select } from "@/components/ui/controls";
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
  video_metrics: { views: number; likes: number } | null;
}

interface Account {
  id: string;
  name: string;
}

const PLATFORM_ORDER = ["youtube", "instagram", "facebook", "tiktok"];

export default function QueuePage() {
  const { data, error, loading, refetch, setError } = useApi<{ videos: VideoRow[] }>("/api/queue");
  const accounts = useApi<{ accounts: Account[] }>("/api/accounts");
  const [busy, setBusy] = useState(false);

  // --- self-upload form state ---
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploadAccountId, setUploadAccountId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadNotice, setUploadNotice] = useState("");

  // --- per-video edit state ---
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  function startEdit(v: VideoRow) {
    setEditingId(v.id);
    setEditTitle(v.title ?? "");
    setEditDescription(v.description ?? "");
  }

  async function saveEdit(id: string) {
    setSavingEdit(true);
    setError("");
    try {
      await apiSend("/api/queue", "PATCH", {
        id,
        title: editTitle,
        description: editDescription,
      });
      setEditingId(null);
      await refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingEdit(false);
    }
  }

  async function removeVideo(id: string) {
    if (!window.confirm("Remove this video from the queue?")) return;
    setError("");
    try {
      await apiSend(`/api/queue?id=${id}`, "DELETE");
      await refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function retryVideo(id: string) {
    setError("");
    try {
      await apiSend("/api/queue", "POST", { video_id: id });
      await refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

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

  async function upload(e: React.FormEvent) {
    e.preventDefault();
    setUploadError("");
    setUploadNotice("");
    const file = fileInput.current?.files?.[0];
    const accountId = uploadAccountId || accountList[0]?.id;
    if (!file || !accountId) {
      setUploadError("pick a video file and a brand first");
      return;
    }
    setUploading(true);
    try {
      const form = new FormData();
      form.set("account_id", accountId);
      form.set("file", file);
      if (title) form.set("title", title);
      if (description) form.set("description", description);
      const res = await fetch("/api/uploads", { method: "POST", body: form });
      const body = (await res.json().catch(() => ({}))) as { error?: string };
      if (!res.ok) throw new Error(body.error || `upload failed (${res.status})`);
      if (fileInput.current) fileInput.current.value = "";
      setTitle("");
      setDescription("");
      setUploadNotice("Video queued — it will be published on this brand's next posting window.");
      await refetch();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
    }
  }

  if (loading || accounts.loading) return <Spinner />;
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (accounts.error) return <ErrorNote>{accounts.error}</ErrorNote>;

  const videos = data?.videos ?? [];
  const accountList = accounts.data?.accounts ?? [];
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
      <div className="mb-4">
        <FadeIn>
          <Card className="glass-strong">
            <form onSubmit={upload} className="space-y-3">
              <p className="flex items-center gap-2 text-sm font-medium">
                <Upload size={14} className="text-accent" /> Upload your own video
              </p>
              <p className="text-[11px] leading-relaxed text-muted">
                Own content skips the scraper and enters the same scheduled queue (.mp4/.mov/.webm).
              </p>
              <div className="grid gap-3 md:grid-cols-3">
                <Field label="Brand">
                  <Select
                    value={uploadAccountId || accountList[0]?.id || ""}
                    onChange={(e) => setUploadAccountId(e.target.value)}
                  >
                    {accountList.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Title (optional)">
                  <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Video title" />
                </Field>
                <Field label="Description (optional — AI fills it if empty)">
                  <Input
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Leave empty for an AI description"
                  />
                </Field>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  ref={fileInput}
                  type="file"
                  accept=".mp4,.mov,.webm,video/mp4,video/quicktime,video/webm"
                  className="text-xs text-muted file:mr-3 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-1.5 file:text-xs file:text-text"
                />
                <Button type="submit" disabled={uploading || accountList.length === 0}>
                  {uploading ? "Uploading…" : "Add to queue"}
                </Button>
              </div>
              <ErrorNote>{uploadError}</ErrorNote>
              {uploadNotice ? (
                <p className="rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-[12px] text-ok">{uploadNotice}</p>
              ) : null}
            </form>
          </Card>
        </FadeIn>
      </div>
      {videos.length === 0 ? (
        <EmptyState
          title="Queue is empty"
          hint="The worker fills this from your TikTok profiles. Make sure a profile is active and the worker is running."
        />
      ) : (
        <div className="space-y-3">
          {videos.map((v, i) => {
            const failed = (v.video_platform_status ?? []).some((s) => s.status === "failed");
            return (
              <FadeIn key={v.id} delay={Math.min(i * 0.03, 0.3)}>
                <Card className="glass-hover flex flex-col gap-2">
                  {editingId === v.id ? (
                    <div className="space-y-2">
                      <Input value={editTitle} onChange={(e) => setEditTitle(e.target.value)} placeholder="Title" />
                      <Input
                        value={editDescription}
                        onChange={(e) => setEditDescription(e.target.value)}
                        placeholder="Description"
                      />
                      <div className="flex gap-2">
                        <Button size="sm" disabled={savingEdit} onClick={() => void saveEdit(v.id)}>
                          {savingEdit ? "Saving…" : "Save"}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingId(null)}>
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <>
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
                        <div className="flex shrink-0 items-center gap-1.5">
                          <span className="glass-chip rounded-full px-2.5 py-0.5 text-[11px] text-muted">
                            #{i + 1} · {timeAgo(v.created_at)}
                          </span>
                          <Button size="sm" variant="ghost" onClick={() => startEdit(v)} aria-label="Edit video">
                            <Pencil size={13} />
                          </Button>
                          <Button size="sm" variant="danger" onClick={() => void removeVideo(v.id)} aria-label="Remove video">
                            <Trash2 size={13} />
                          </Button>
                        </div>
                      </div>
                    </>
                  )}
                  <div className="flex flex-wrap items-center gap-2">
                    {v.video_metrics && (v.video_metrics.views > 0 || v.video_metrics.likes > 0) ? (
                      <span className="glass-chip flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] text-muted">
                        <TrendingUp size={11} className="text-accent-2" />
                        {v.video_metrics.views} views · {v.video_metrics.likes} likes
                      </span>
                    ) : null}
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
                        onClick={() => void retry(v.id)}
                      >
                        <RotateCcw size={13} />
                        Retry failed platforms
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
