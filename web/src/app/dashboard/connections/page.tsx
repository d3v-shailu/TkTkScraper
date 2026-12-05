"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Link2, Plug, Trash2, Webhook, BrainCircuit, Send, Music2 } from "lucide-react";
import { FacebookIcon, InstagramIcon, YoutubeIcon } from "@/components/ui/brand-icons";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle, Field, Input, Select } from "@/components/ui/controls";
import { EmptyState, ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { CONNECTION_KINDS, kindSpec, type ConnectionKind } from "@/lib/connections";
import { timeAgo } from "@/lib/format";
import { apiSend, useApi } from "@/lib/use-api";

interface Account {
  id: string;
  name: string;
}
interface Connection {
  id: string;
  account_id: string | null;
  kind: string;
  label: string;
  metadata: Record<string, string> | null;
  status: string;
  status_message: string | null;
  last_checked_at: string | null;
}

const KIND_ICON: Record<string, React.ReactNode> = {
  apify: <Webhook size={14} className="text-accent" />,
  openrouter: <BrainCircuit size={14} className="text-accent" />,
  nvidia: <BrainCircuit size={14} className="text-accent" />,
  youtube: <YoutubeIcon className="h-3.5 w-3.5 text-err" />,
  facebook: <FacebookIcon className="h-3.5 w-3.5 text-accent" />,
  instagram: <InstagramIcon className="h-3.5 w-3.5 text-accent-2" />,
  tiktok: <Music2 size={14} className="text-text" />,
  telegram: <Send size={14} className="text-accent-3" />,
};

const STATUS_TONE: Record<string, "ok" | "err" | "warn" | "neutral"> = {
  connected: "ok",
  error: "err",
  expired: "warn",
  revoked: "err",
};

const OAUTH_LINK_CLASS =
  "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium btn-glass text-white transition-all";

/** One-click connect buttons, shown only when the server has the OAuth app configured. */
function oauthButtons(
  spec: ReturnType<typeof kindSpec> & {},
  accountId: string,
  accountList: Account[],
  status?: { google: boolean; meta: boolean } | null,
): React.ReactNode {
  if (!status) return null;
  const target = accountId || accountList[0]?.id || "";
  const noBrand = accountList.length === 0;
  const links: { href: string; title: string }[] = [];
  if (spec.kind === "youtube" && status.google) {
    links.push({ href: `/api/oauth/google/start?account=${target}`, title: "Connect with Google" });
  }
  if ((spec.kind === "facebook" || spec.kind === "instagram") && status.meta) {
    links.push({ href: `/api/oauth/meta/start?account=${target}`, title: "Connect with Meta" });
  }
  if (links.length === 0) return null;
  return (
    <div className="space-y-2 rounded-xl border border-white/10 bg-white/5 p-3">
      <p className="text-[11px] text-muted">
        One-click connect (recommended — no need to paste tokens):
      </p>
      <div className="flex flex-wrap gap-2">
        {links.map((l) =>
          noBrand ? (
            <span key={l.href} className={`${OAUTH_LINK_CLASS} cursor-not-allowed opacity-50`}>
              {l.title}
            </span>
          ) : (
            <a key={l.href} href={l.href} className={OAUTH_LINK_CLASS}>
              {l.title}
            </a>
          )
        )}
      </div>
    </div>
  );
}

export default function ConnectionsPage() {
  const accounts = useApi<{ accounts: Account[] }>("/api/accounts");
  const conns = useApi<{ connections: Connection[] }>("/api/connections");
  const oauth = useApi<{ google: boolean; meta: boolean }>("/api/oauth/status");
  const [kind, setKind] = useState<ConnectionKind>("apify");
  const [values, setValues] = useState<Record<string, string>>({});
  const [label, setLabel] = useState("");
  const [accountId, setAccountId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  // OAuth callbacks land back on this page with a query flag.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("oauth") === "error") {
      setNotice("");
      setError(`Connection failed: ${params.get("detail") || "unknown error"}`);
    } else if (params.get("connected")) {
      setError("");
      setNotice(
        params.get("connected") === "meta"
          ? `Connected ${params.get("stored") || "0"} Facebook/Instagram connection(s).`
          : "Connected with Google. YouTube is ready to publish."
      );
    }
    if (params.get("oauth") || params.get("connected")) {
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);

  const spec = kindSpec(kind)!;
  const accountList = accounts.data?.accounts ?? [];
  const connList = conns.data?.connections ?? [];

  function set(name: string, value: string) {
    setValues((prev) => ({ ...prev, [name]: value }));
  }

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await apiSend("/api/connections", "POST", {
        kind,
        label: label || undefined,
        account_id: spec.perAccount ? accountId || accountList[0]?.id : undefined,
        values,
      });
      setValues({});
      setLabel("");
      await conns.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(c: Connection) {
    setError("");
    try {
      await apiSend(`/api/connections?id=${c.id}`, "DELETE");
      await conns.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (accounts.loading || conns.loading) return <Spinner />;
  if (accounts.error) return <ErrorNote>{accounts.error}</ErrorNote>;
  if (conns.error) return <ErrorNote>{conns.error}</ErrorNote>;

  return (
    <div>
      <PageHeader
        title="Connections"
        subtitle="API keys and platform tokens. Secrets are encrypted with AES-256-GCM and never shown again."
      />
      <div className="grid gap-4 md:grid-cols-2">
        <FadeIn>
          <Card className="glass-strong">
            <form onSubmit={add} className="space-y-3">
              <CardTitle className="flex items-center gap-2">
                <Plug size={14} className="text-accent" /> Add a connection
              </CardTitle>
              {oauthButtons(spec, accountId, accountList, oauth.data)}
              <Field label="Type">
                <Select value={kind} onChange={(e) => { setKind(e.target.value as ConnectionKind); setValues({}); }}>
                  {CONNECTION_KINDS.map((k) => (
                    <option key={k.kind} value={k.kind}>
                      {k.title}
                      {k.perAccount ? " (per brand)" : " (account-wide)"}
                    </option>
                  ))}
                </Select>
              </Field>
              <p className="text-[11px] leading-relaxed text-muted">{spec.help}</p>
              {spec.perAccount ? (
                <Field label="Brand">
                  <Select value={accountId || accountList[0]?.id} onChange={(e) => setAccountId(e.target.value)}>
                    {accountList.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </Select>
                </Field>
              ) : null}
              {spec.perAccount && accountList.length === 0 ? (
                <p className="text-[11px] leading-relaxed text-err">
                  No brands yet — create one on the Brands & profiles page (or the onboarding wizard)
                  first; {spec.title} connections belong to a brand.
                </p>
              ) : null}
              {spec.secretFields.map((f) => (
                <Field key={f.name} label={f.label}>
                  <Input
                    required
                    type="password"
                    autoComplete="off"
                    value={values[f.name] ?? ""}
                    onChange={(e) => set(f.name, e.target.value)}
                    placeholder={f.placeholder}
                  />
                </Field>
              ))}
              {spec.metadataFields.map((f) => (
                <Field key={f.name} label={f.label}>
                  <Input
                    value={values[f.name] ?? ""}
                    onChange={(e) => set(f.name, e.target.value)}
                    placeholder={f.placeholder}
                  />
                </Field>
              ))}
              <Field label="Label (optional)">
                <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="default" />
              </Field>
              <ErrorNote>{error}</ErrorNote>
              {notice ? (
                <p className="rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-[12px] text-ok">{notice}</p>
              ) : null}
              <Button
                type="submit"
                disabled={busy || (spec.perAccount && accountList.length === 0)}
                className="w-full"
              >
                {busy ? "Saving…" : `Add ${spec.title} connection`}
              </Button>
            </form>
          </Card>
        </FadeIn>

        <div className="space-y-3">
          {connList.length === 0 ? (
            <EmptyState
              title="Nothing connected yet"
              hint="Add at least Apify + one AI provider, and platform tokens for the brands you publish to."
            />
          ) : (
            connList.map((c, i) => (
              <motion.div key={c.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i * 0.04, 0.3) }}>
                <Card className="glass-hover flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">
                      <span className="mr-1.5 inline-flex align-middle" aria-hidden>{KIND_ICON[c.kind] ?? <Link2 size={13} className="text-accent" />}</span>
                      {c.kind} <span className="text-xs font-normal text-muted">· {c.label}</span>
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted">
                      {c.account_id
                        ? accountList.find((a) => a.id === c.account_id)?.name ?? "brand"
                        : "account-wide"}
                      {" · checked "}
                      {timeAgo(c.last_checked_at)}
                    </p>
                    {c.metadata && Object.keys(c.metadata).length > 0 ? (
                      <p className="mt-0.5 text-[11px] text-muted">
                        {Object.entries(c.metadata)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(" · ")}
                      </p>
                    ) : null}
                    {c.status_message ? (
                      <p className="mt-1 text-[11px] text-err/90">{c.status_message}</p>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge tone={STATUS_TONE[c.status] ?? "neutral"}>{c.status}</Badge>
                    <Button size="sm" variant="danger" onClick={() => void remove(c)}>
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
