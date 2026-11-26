"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, ArrowRight, Check, Clapperboard, PartyPopper } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, Field, Input, Select } from "@/components/ui/controls";
import { ErrorNote } from "@/components/ui/feedback";
import { CONNECTION_KINDS, kindSpec, type ConnectionKind } from "@/lib/connections";
import { PLATFORMS, QUEUE_MODES, TIMEZONES, isValidPostingTime, type PlatformValue } from "@/lib/schedule";
import { apiSend } from "@/lib/use-api";

const STEP_TITLES = ["Welcome", "API keys", "Brand", "TikTok profiles", "Platform tokens", "Done"];

interface Account {
  id: string;
  name: string;
}

function timeZoneOptions(): string[] {
  try {
    const supported = Intl.supportedValuesOf("timeZone") as string[];
    return [...new Set([...TIMEZONES, ...supported])];
  } catch {
    return [...TIMEZONES];
  }
}

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // step 1: api keys
  const [apifyToken, setApifyToken] = useState("");
  const [aiProvider, setAiProvider] = useState<"openrouter" | "nvidia">("openrouter");
  const [aiToken, setAiToken] = useState("");

  // step 2: brand
  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [videosPerDay, setVideosPerDay] = useState("2");
  const [times, setTimes] = useState("09:00, 18:00");
  const [platforms, setPlatforms] = useState<PlatformValue[]>(["youtube"]);
  const [queueMode, setQueueMode] = useState<"newest_first" | "oldest_first">("newest_first");

  // step 3: profiles
  const [usernames, setUsernames] = useState("");
  const [theme, setTheme] = useState("");
  const [videoLimit, setVideoLimit] = useState("50");

  // step 4: platform tokens
  const [accountId, setAccountId] = useState<string | null>(null);
  const [tokens, setTokens] = useState<Record<string, Record<string, string>>>({});

  const zones = useMemo(timeZoneOptions, []);

  const parsedTimes = times
    .split(/[,\s]+/)
    .map((t) => t.trim())
    .filter(Boolean);
  const timesValid = parsedTimes.length > 0 && parsedTimes.every(isValidPostingTime);

  async function connect(kind: ConnectionKind, values: Record<string, string>, brandId?: string) {
    await apiSend("/api/connections", "POST", {
      kind,
      account_id: kindSpec(kind)?.perAccount ? brandId : undefined,
      values,
    });
  }

  async function finishStep2() {
    setBusy(true);
    setError("");
    try {
      const account = await apiSend<{ account: Account }>("/api/accounts", "POST", {
        name,
        timezone,
        videos_per_day: Number(videosPerDay),
        posting_times: parsedTimes,
        enabled_platforms: platforms,
        queue_mode: queueMode,
      });
      setAccountId(account.account.id);
      if (apifyToken.trim()) {
        await connect("apify", { token: apifyToken.trim() });
      }
      if (aiToken.trim()) {
        await connect(aiProvider, { token: aiToken.trim() });
      }
      setStep(3);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function finishStep3() {
    setBusy(true);
    setError("");
    try {
      const handles = usernames
        .split(/[,\s]+/)
        .map((u) => u.trim().toLowerCase().replace(/^@/, ""))
        .filter(Boolean);
      if (handles.length === 0) {
        setError("add at least one username");
        return;
      }
      for (const username of handles) {
        await apiSend("/api/profiles", "POST", {
          account_id: accountId,
          username,
          theme,
          video_limit: Number(videoLimit),
        });
      }
      setStep(4);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function finishStep4() {
    setBusy(true);
    setError("");
    try {
      for (const kind of ["youtube", "facebook", "instagram"] as ConnectionKind[]) {
        const values = tokens[kind];
        if (!values) continue;
        const hasAny = Object.values(values).some((v) => v.trim());
        if (!hasAny) continue;
        await connect(kind, values, accountId ?? undefined);
      }
      setStep(5);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const canNext =
    step === 0 ||
    (step === 1 && apifyToken.trim() && aiToken.trim()) ||
    (step === 2 && name.trim() && timesValid && platforms.length > 0) ||
    step === 3 ||
    step === 4 ||
    step === 5;

  const stepError = step === 2 && !timesValid ? "Posting times must be HH:MM, 24h (e.g. 09:00, 18:00)." : "";

  async function next() {
    if (step === 2) return finishStep2();
    if (step === 3) return finishStep3();
    if (step === 4) return finishStep4();
    setError("");
    setStep((s) => s + 1);
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-10">
      <div className="mb-6 flex items-center gap-2">
        {STEP_TITLES.map((t, i) => (
          <div key={t} className="flex flex-1 flex-col gap-1.5">
            <div
              className={`h-1 rounded-full transition-all duration-300 ${
                i <= step
                  ? "bg-gradient-to-r from-accent to-accent-2 shadow-[0_0_12px_rgba(124,154,255,0.5)]"
                  : "bg-white/10"
              }`}
            />
            <span className={`text-[10px] ${i === step ? "text-text" : "text-muted"}`}>{t}</span>
          </div>
        ))}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={step}
          initial={{ opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -24 }}
          transition={{ duration: 0.25, ease: "easeOut" }}
        >
          <Card className="glass-strong">
            {step === 0 ? (
              <div className="space-y-3">
                <div className="flex items-center gap-2.5">
                  <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-accent-2 text-white shadow-lg shadow-accent/30">
                    <Clapperboard size={16} />
                  </span>
                  <h1 className="text-lg font-semibold">Welcome to ReelFlow</h1>
                </div>
                <p className="text-sm leading-relaxed text-muted">
                  Five quick steps: your API keys, a brand, TikTok profiles to scrape, and platform
                  tokens for publishing. You can change everything later in the dashboard.
                </p>
                <ul className="space-y-1.5 text-sm text-muted">
                  <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-accent" /> Apify token — scrapes TikTok</li>
                  <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-accent" /> OpenRouter or NVIDIA key — writes titles/descriptions</li>
                  <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-accent" /> Brand — schedule, daily cap, platforms</li>
                  <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-accent" /> TikTok usernames</li>
                  <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-accent" /> YouTube / Facebook / Instagram tokens (optional now)</li>
                </ul>
              </div>
            ) : null}

            {step === 1 ? (
              <div className="space-y-3">
                <h1 className="text-lg font-semibold">API keys</h1>
                <Field label="Apify API token" hint="Apify Console → Settings → API.">
                  <Input
                    type="password"
                    autoComplete="off"
                    value={apifyToken}
                    onChange={(e) => setApifyToken(e.target.value)}
                    placeholder="apify_api_..."
                  />
                </Field>
                <Field label="AI provider">
                  <Select value={aiProvider} onChange={(e) => setAiProvider(e.target.value as "openrouter" | "nvidia")}>
                    <option value="openrouter">OpenRouter</option>
                    <option value="nvidia">NVIDIA NIM</option>
                  </Select>
                </Field>
                <Field
                  label={aiProvider === "openrouter" ? "OpenRouter API key" : "NVIDIA API key"}
                  hint={aiProvider === "openrouter" ? "openrouter.ai/keys" : "build.nvidia.com"}
                >
                  <Input
                    type="password"
                    autoComplete="off"
                    value={aiToken}
                    onChange={(e) => setAiToken(e.target.value)}
                    placeholder={aiProvider === "openrouter" ? "sk-or-v1-..." : "nvapi-..."}
                  />
                </Field>
              </div>
            ) : null}

            {step === 2 ? (
              <div className="space-y-3">
                <h1 className="text-lg font-semibold">Your brand</h1>
                <Field label="Brand name">
                  <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="My brand" />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Timezone">
                    <Select value={timezone} onChange={(e) => setTimezone(e.target.value)}>
                      {zones.map((z) => (
                        <option key={z} value={z}>
                          {z}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Videos per day" hint="1-6">
                    <Input
                      type="number"
                      min={1}
                      max={6}
                      value={videosPerDay}
                      onChange={(e) => setVideosPerDay(e.target.value)}
                    />
                  </Field>
                </div>
                <Field label="Posting times" hint="Comma separated, 24h HH:MM.">
                  <Input value={times} onChange={(e) => setTimes(e.target.value)} placeholder="09:00, 18:00" />
                </Field>
                <Field label="Publish to">
                  <div className="flex gap-2">
                    {PLATFORMS.map((p) => {
                      const on = platforms.includes(p.value);
                      return (
                        <button
                          key={p.value}
                          type="button"
                          onClick={() =>
                            setPlatforms((prev) =>
                              on ? prev.filter((x) => x !== p.value) : [...prev, p.value],
                            )
                          }
                          className={`rounded-xl border px-3 py-1.5 text-sm backdrop-blur-sm transition-all ${
                            on
                              ? "border-accent/50 bg-accent/20 text-text shadow-[0_0_16px_rgba(124,154,255,0.2),inset_0_1px_0_rgba(255,255,255,0.15)]"
                              : "border-white/10 bg-white/[0.04] text-muted hover:text-text"
                          }`}
                        >
                          {p.label}
                        </button>
                      );
                    })}
                  </div>
                </Field>
                <Field label="Queue order">
                  <Select value={queueMode} onChange={(e) => setQueueMode(e.target.value as "newest_first" | "oldest_first")}>
                    {QUEUE_MODES.map((q) => (
                      <option key={q.value} value={q.value}>
                        {q.label} — {q.hint}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
            ) : null}

            {step === 3 ? (
              <div className="space-y-3">
                <h1 className="text-lg font-semibold">TikTok profiles</h1>
                <Field label="Usernames" hint="One or more, separated by spaces or commas. Without @.">
                  <Input value={usernames} onChange={(e) => setUsernames(e.target.value)} placeholder="user1 user2" />
                </Field>
                <Field label="Theme (optional)" hint="Context for the AI when it writes descriptions.">
                  <Input value={theme} onChange={(e) => setTheme(e.target.value)} placeholder="e.g. street food" />
                </Field>
                <Field label="Video limit per scrape">
                  <Input
                    type="number"
                    min={1}
                    max={5000}
                    value={videoLimit}
                    onChange={(e) => setVideoLimit(e.target.value)}
                  />
                </Field>
              </div>
            ) : null}

            {step === 4 ? (
              <div className="space-y-4">
                <h1 className="text-lg font-semibold">Platform tokens</h1>
                <p className="text-xs leading-relaxed text-muted">
                  Optional — you can add these later in Connections. Leave everything blank to skip.
                  The brand <Badge tone="accent">{name || "brand"}</Badge> is already created.
                </p>
                {(["youtube", "facebook", "instagram"] as ConnectionKind[]).map((kind) => {
                  const spec = kindSpec(kind)!;
                  return (
                    <div key={kind} className="glass rounded-xl p-3">
                      <p className="mb-2 text-sm font-medium">{spec.title}</p>
                      <div className="space-y-2">
                        {spec.secretFields.map((f) => (
                          <Field key={f.name} label={f.label}>
                            <Input
                              type="password"
                              autoComplete="off"
                              value={tokens[kind]?.[f.name] ?? ""}
                              onChange={(e) =>
                                setTokens((prev) => ({
                                  ...prev,
                                  [kind]: { ...prev[kind], [f.name]: e.target.value },
                                }))
                              }
                            />
                          </Field>
                        ))}
                        {spec.metadataFields.map((f) => (
                          <Field key={f.name} label={f.label}>
                            <Input
                              value={tokens[kind]?.[f.name] ?? ""}
                              onChange={(e) =>
                                setTokens((prev) => ({
                                  ...prev,
                                  [kind]: { ...prev[kind], [f.name]: e.target.value },
                                }))
                              }
                            />
                          </Field>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : null}

            {step === 5 ? (
              <div className="flex flex-col items-center gap-3 py-6 text-center">
                <span className="grid h-12 w-12 place-items-center rounded-full border border-ok/30 bg-ok/15 text-ok shadow-[0_0_24px_rgba(52,211,153,0.25)]">
                  <PartyPopper size={22} />
                </span>
                <h1 className="text-lg font-semibold">You&apos;re all set</h1>
                <p className="max-w-sm text-sm leading-relaxed text-muted">
                  The worker will scrape on its interval, write descriptions with{" "}
                  {CONNECTION_KINDS.find((k) => k.kind === aiProvider)?.title}, and upload to{" "}
                  {platforms.join(", ")} at {parsedTimes.join(", ")} ({timezone}).
                </p>
                <Button onClick={() => router.push("/dashboard")}>Open dashboard</Button>
              </div>
            ) : null}

            <div className="mt-5 space-y-3">
              <ErrorNote>{error || stepError}</ErrorNote>
              {step < 5 ? (
                <div className="flex justify-between">
                  <Button
                    variant="ghost"
                    disabled={step === 0 || busy}
                    onClick={() => {
                      setError("");
                      setStep((s) => Math.max(0, s - 1));
                    }}
                  >
                    <ArrowLeft size={14} /> Back
                  </Button>
                  <Button disabled={!canNext || busy || !!stepError} onClick={() => void next()}>
                    {busy ? "Saving…" : step === 4 ? "Finish" : "Continue"} <ArrowRight size={14} />
                  </Button>
                </div>
              ) : null}
            </div>
          </Card>
        </motion.div>
      </AnimatePresence>

      {step === 4 ? (
        <button
          type="button"
          className="mt-4 flex items-center gap-1 self-center text-xs text-muted transition-colors hover:text-text"
          onClick={() => setStep(5)}
        >
          <Check size={12} /> Skip for now
        </button>
      ) : null}
    </main>
  );
}
