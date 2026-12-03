"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { Pause, Play, Store, Trash2, UserRoundPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle, Field, Input, Select } from "@/components/ui/controls";
import { EmptyState, ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { formatPostingTimes, PLATFORMS, QUEUE_MODES, TIMEZONES, type PlatformValue } from "@/lib/schedule";
import { timeAgo } from "@/lib/format";
import { apiSend, useApi } from "@/lib/use-api";

interface Account {
  id: string;
  name: string;
  timezone: string;
  videos_per_day: number;
  posting_times: string[];
  enabled_platforms: string[];
  queue_mode: string;
  paused: boolean;
}
interface Profile {
  id: string;
  account_id: string;
  username: string;
  theme: string | null;
  video_limit: number;
  active: boolean;
  last_scraped_at: string | null;
}

function BrandEditor({ account, onDone }: { account: Account; onDone: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [platforms, setPlatforms] = useState<PlatformValue[]>(
    account.enabled_platforms as PlatformValue[],
  );
  const [times, setTimes] = useState(account.posting_times.join(", "));

  async function save() {
    setBusy(true);
    setError("");
    try {
      await apiSend("/api/accounts", "PATCH", {
        id: account.id,
        timezone: (document.getElementById(`tz-${account.id}`) as HTMLSelectElement)?.value,
        videos_per_day: Number((document.getElementById(`vpd-${account.id}`) as HTMLInputElement)?.value),
        posting_times: times.split(/[,\s]+/).map((t) => t.trim()).filter(Boolean),
        enabled_platforms: platforms,
        queue_mode: (document.getElementById(`qm-${account.id}`) as HTMLSelectElement)?.value,
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 space-y-3 border-t border-border pt-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Timezone">
          <Select id={`tz-${account.id}`} defaultValue={account.timezone}>
            {TIMEZONES.map((z) => (
              <option key={z} value={z}>
                {z}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Videos per day" hint="1-6">
          <Input id={`vpd-${account.id}`} type="number" min={1} max={6} defaultValue={account.videos_per_day} />
        </Field>
      </div>
      <Field label="Posting times" hint="Comma separated, 24h HH:MM.">
        <Input value={times} onChange={(e) => setTimes(e.target.value)} />
      </Field>
      <Field label="Publish to">
        <div className="flex gap-2">
          {PLATFORMS.map((p) => {
            const on = platforms.includes(p.value);
            return (
              <button
                key={p.value}
                type="button"
                onClick={() => setPlatforms((prev) => (on ? prev.filter((x) => x !== p.value) : [...prev, p.value]))}
                className={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${
                  on ? "border-accent bg-accent/15 text-text" : "border-border text-muted hover:text-text"
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </Field>
      <Field label="Queue order">
        <Select id={`qm-${account.id}`} defaultValue={account.queue_mode}>
          {QUEUE_MODES.map((q) => (
            <option key={q.value} value={q.value}>
              {q.label}
            </option>
          ))}
        </Select>
      </Field>
      <ErrorNote>{error}</ErrorNote>
      <div className="flex gap-2">
        <Button size="sm" disabled={busy} onClick={() => void save()}>
          {busy ? "Saving…" : "Save"}
        </Button>
        <Button size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

export default function ProfilesPage() {
  const accounts = useApi<{ accounts: Account[] }>("/api/accounts");
  const profiles = useApi<{ profiles: Profile[] }>("/api/profiles");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [theme, setTheme] = useState("");
  const [limit, setLimit] = useState("50");
  const [accountId, setAccountId] = useState("");
  const [brandName, setBrandName] = useState("");
  const [brandBusy, setBrandBusy] = useState(false);

  const accountList = accounts.data?.accounts ?? [];
  const profileList = profiles.data?.profiles ?? [];

  async function addBrand(e: React.FormEvent) {
    e.preventDefault();
    const name = brandName.trim();
    if (!name) return;
    setBrandBusy(true);
    setError("");
    try {
      await apiSend("/api/accounts", "POST", {
        name,
        timezone: "UTC",
        videos_per_day: 1,
        posting_times: ["09:00"],
        enabled_platforms: ["youtube"],
        queue_mode: "newest_first",
      });
      setBrandName("");
      await accounts.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBrandBusy(false);
    }
  }

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await apiSend("/api/profiles", "POST", {
        account_id: accountId || accountList[0]?.id,
        username,
        theme,
        video_limit: Number(limit),
      });
      setUsername("");
      setTheme("");
      await profiles.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleProfile(p: Profile) {
    setError("");
    try {
      await apiSend("/api/profiles", "PATCH", { id: p.id, active: !p.active });
      await profiles.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function removeProfile(p: Profile) {
    setError("");
    try {
      await apiSend(`/api/profiles?id=${p.id}`, "DELETE");
      await profiles.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function togglePause(a: Account) {
    setError("");
    try {
      await apiSend("/api/accounts", "PATCH", { id: a.id, paused: !a.paused });
      await accounts.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (accounts.loading || profiles.loading) return <Spinner />;
  if (accounts.error) return <ErrorNote>{accounts.error}</ErrorNote>;
  if (profiles.error) return <ErrorNote>{profiles.error}</ErrorNote>;

  return (
    <div>
      <PageHeader title="Brands & profiles" subtitle="Brand schedules, and the TikTok profiles scraped for each." />

      <FadeIn>
        <Card className="mb-6">
          <CardTitle className="flex items-center gap-2">
            <Store size={14} className="text-accent" /> Brands
          </CardTitle>
          <div className="mt-3 space-y-3">
            {accountList.length === 0 ? (
              <p className="text-xs text-muted">No brands yet — run the onboarding wizard.</p>
            ) : (
              accountList.map((a) => (
                <div key={a.id} className="glass rounded-xl p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-sm font-medium">{a.name}</p>
                      <p className="mt-0.5 text-[11px] text-muted">
                        {a.timezone} · {a.videos_per_day}/day at {formatPostingTimes(a.posting_times ?? [])} ·{" "}
                        {a.enabled_platforms?.join(", ")}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={a.paused ? "warn" : "ok"}>{a.paused ? "paused" : "active"}</Badge>
                      <Button size="sm" variant="subtle" onClick={() => void togglePause(a)}>
                        {a.paused ? <Play size={13} /> : <Pause size={13} />}
                        {a.paused ? "Resume" : "Pause"}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setEditing(editing === a.id ? null : a.id)}
                      >
                        {editing === a.id ? "Close" : "Edit"}
                      </Button>
                    </div>
                  </div>
                  {editing === a.id ? (
                    <BrandEditor account={a} onDone={() => { setEditing(null); void accounts.refetch(); }} />
                  ) : null}
                </div>
              ))
            )}
          </div>
        </Card>
      </FadeIn>

      <div className="grid gap-4 md:grid-cols-2">
        <FadeIn delay={0.05}>
          <Card>
            <CardTitle className="flex items-center gap-2">
            <UserRoundPlus size={14} className="text-accent" /> Add TikTok profile
          </CardTitle>
            {accountList.length === 0 ? (
              <form onSubmit={addBrand} className="mt-3 space-y-3">
                <p className="text-[11px] leading-relaxed text-muted">
                  A TikTok profile belongs to a brand, and there are no brands yet. Create one here
                  (schedule can be changed later) or run the onboarding wizard.
                </p>
                <Field label="Brand name">
                  <Input
                    required
                    value={brandName}
                    onChange={(e) => setBrandName(e.target.value)}
                    placeholder="My brand"
                  />
                </Field>
                <ErrorNote>{error}</ErrorNote>
                <Button type="submit" disabled={brandBusy} className="w-full">
                  {brandBusy ? "Creating…" : "Create brand"}
                </Button>
              </form>
            ) : (
              <form onSubmit={add} className="mt-3 space-y-3">
              <Field label="Brand">
                <Select value={accountId || accountList[0]?.id} onChange={(e) => setAccountId(e.target.value)}>
                  {accountList.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Username" hint="Without the @.">
                <Input required value={username} onChange={(e) => setUsername(e.target.value)} placeholder="username" />
              </Field>
              <Field label="Theme (optional)" hint="Context for the AI when it writes descriptions.">
                <Input value={theme} onChange={(e) => setTheme(e.target.value)} placeholder="e.g. motivation, cooking" />
              </Field>
              <Field label="Video limit per scrape">
                <Input type="number" min={1} max={5000} value={limit} onChange={(e) => setLimit(e.target.value)} />
              </Field>
              <ErrorNote>{error}</ErrorNote>
              <Button type="submit" disabled={busy} className="w-full">
                {busy ? "Adding…" : "Add profile"}
              </Button>
            </form>
            )}
          </Card>
        </FadeIn>

        <div className="space-y-3">
          {profileList.length === 0 ? (
            <EmptyState title="No profiles yet" hint="Add your first TikTok username on the left." />
          ) : (
            profileList.map((p, i) => (
              <motion.div key={p.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i * 0.04, 0.3) }}>
                <Card className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">@{p.username}</p>
                    <p className="mt-0.5 text-xs text-muted">
                      {accountList.find((a) => a.id === p.account_id)?.name ?? "?"} · limit {p.video_limit}
                      {p.theme ? ` · ${p.theme}` : ""}
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted">last scraped: {timeAgo(p.last_scraped_at)}</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge tone={p.active ? "ok" : "neutral"}>{p.active ? "active" : "paused"}</Badge>
                    <Button size="sm" variant="subtle" onClick={() => void toggleProfile(p)}>
                      {p.active ? <Pause size={13} /> : <Play size={13} />}
                      {p.active ? "Pause" : "Resume"}
                    </Button>
                    <Button size="sm" variant="danger" onClick={() => void removeProfile(p)}>
                      <Trash2 size={13} />
                      Delete
                    </Button>
                  </div>
                </Card>
              </motion.div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
