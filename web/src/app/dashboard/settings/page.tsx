"use client";

import { useEffect, useState } from "react";
import { BrainCircuit, Download, Save, SlidersHorizontal, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, Field, Input, Select } from "@/components/ui/controls";
import { ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { apiSend, useApi } from "@/lib/use-api";

interface Settings {
  ai_provider: string;
  ai_primary_model: string | null;
  ai_fallback_model: string | null;
  ai_requests_per_minute: number;
  apify_actor_id: string;
  scrape_interval_hours: number;
}

export default function SettingsPage() {
  const { data, error, loading, refetch } = useApi<{ settings: Settings | null }>("/api/settings");
  const [form, setForm] = useState<Partial<Settings>>({});
  const [message, setMessage] = useState("");
  const [saveError, setSaveError] = useState("");
  const [busy, setBusy] = useState(false);

  const [confirmText, setConfirmText] = useState("");
  const [dangerBusy, setDangerBusy] = useState(false);
  const [dangerError, setDangerError] = useState("");

  useEffect(() => {
    if (data?.settings) setForm(data.settings);
  }, [data]);

  if (loading) return <Spinner />;
  if (error) return <ErrorNote>{error}</ErrorNote>;

  const s = form;

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function deleteAccount() {
    if (confirmText !== "DELETE") {
      setDangerError('type "DELETE" below to confirm');
      return;
    }
    setDangerBusy(true);
    setDangerError("");
    try {
      const { supabaseBrowser } = await import("@/lib/supabase/client");
      await apiSend("/api/gdpr/delete", "DELETE", { confirm: "DELETE" });
      await supabaseBrowser().auth.signOut();
      window.location.href = "/";
    } catch (err) {
      setDangerError(err instanceof Error ? err.message : String(err));
      setDangerBusy(false);
    }
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setMessage("");
    setSaveError("");
    setBusy(true);
    try {
      await apiSend("/api/settings", "PATCH", {
        ai_provider: s.ai_provider,
        ai_primary_model: s.ai_primary_model ?? "",
        ai_fallback_model: s.ai_fallback_model ?? "",
        ai_requests_per_minute: Number(s.ai_requests_per_minute),
        apify_actor_id: s.apify_actor_id,
        scrape_interval_hours: Number(s.scrape_interval_hours),
      });
      setMessage("Saved.");
      await refetch();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader title="Settings" subtitle="Worker-wide defaults. Per-brand schedules live on each brand." />
      <FadeIn>
        <Card className="glass-strong max-w-xl">
          <form onSubmit={save} className="space-y-4">
            <div>
              <CardTitle className="flex items-center gap-2">
                <BrainCircuit size={14} className="text-accent" /> AI description generation
              </CardTitle>
              <div className="mt-3 space-y-3">
                <Field label="Provider">
                  <Select value={s.ai_provider ?? "openrouter"} onChange={(e) => set("ai_provider", e.target.value)}>
                    <option value="openrouter">OpenRouter</option>
                    <option value="nvidia">NVIDIA NIM</option>
                  </Select>
                </Field>
                <Field label="Primary model">
                  <Input
                    value={s.ai_primary_model ?? ""}
                    onChange={(e) => set("ai_primary_model", e.target.value)}
                    placeholder="openai/gpt-4o-mini"
                  />
                </Field>
                <Field label="Fallback model">
                  <Input
                    value={s.ai_fallback_model ?? ""}
                    onChange={(e) => set("ai_fallback_model", e.target.value)}
                    placeholder="meta/llama-3.1-70b-instruct"
                  />
                </Field>
                <Field label="Requests per minute">
                  <Input
                    type="number"
                    min={1}
                    max={600}
                    value={s.ai_requests_per_minute ?? 10}
                    onChange={(e) => set("ai_requests_per_minute", Number(e.target.value))}
                  />
                </Field>
              </div>
            </div>
            <div>
              <CardTitle className="flex items-center gap-2">
                <SlidersHorizontal size={14} className="text-accent" /> Scraping
              </CardTitle>
              <div className="mt-3 space-y-3">
                <Field label="Apify actor" hint="Default clockworks~tiktok-scraper works for most users.">
                  <Input
                    value={s.apify_actor_id ?? ""}
                    onChange={(e) => set("apify_actor_id", e.target.value)}
                  />
                </Field>
                <Field label="Scrape interval (hours)">
                  <Input
                    type="number"
                    min={1}
                    max={168}
                    value={s.scrape_interval_hours ?? 24}
                    onChange={(e) => set("scrape_interval_hours", Number(e.target.value))}
                  />
                </Field>
              </div>
            </div>
            <ErrorNote>{saveError}</ErrorNote>
            {message ? (
              <div className="rounded-lg border border-ok/30 bg-ok/10 px-3 py-2 text-xs text-ok">{message}</div>
            ) : null}
            <Button type="submit" disabled={busy}>
              <Save size={14} />
              {busy ? "Saving…" : "Save settings"}
            </Button>
          </form>
        </Card>
      </FadeIn>

      <FadeIn delay={0.08}>
        <Card className="glass-strong mt-4 border-err/20">
          <CardTitle className="flex items-center gap-2 text-err">
            <Trash2 size={14} /> Danger zone
          </CardTitle>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div>
              <p className="text-[12px] text-muted">
                Download every row associated with your account as JSON (GDPR data portability).
              </p>
              <a
                href="/api/gdpr/export"
                className="mt-2 inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs transition-colors hover:bg-white/10"
              >
                <Download size={13} /> Export my data
              </a>
            </div>
            <div>
              <p className="text-[12px] text-muted">
                Permanently delete your account, all brands, queues, tokens and uploads. This cannot
                be undone.
              </p>
              <div className="mt-2 flex items-center gap-2">
                <Input
                  value={confirmText}
                  onChange={(e) => setConfirmText(e.target.value)}
                  placeholder='type "DELETE"'
                  className="max-w-[140px]"
                />
                <Button variant="danger" disabled={dangerBusy} onClick={() => void deleteAccount()}>
                  {dangerBusy ? "Deleting…" : "Delete my account"}
                </Button>
              </div>
            </div>
          </div>
          <ErrorNote>{dangerError}</ErrorNote>
        </Card>
      </FadeIn>
    </div>
  );
}
