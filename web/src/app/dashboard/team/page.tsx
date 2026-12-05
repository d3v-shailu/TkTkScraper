"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { UserPlus, Users, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle, Field, Input } from "@/components/ui/controls";
import { EmptyState, ErrorNote, FadeIn, PageHeader, Spinner } from "@/components/ui/feedback";
import { apiSend, useApi } from "@/lib/use-api";

interface Member {
  id: string;
  user_id: string;
  role: string;
  email: string;
  created_at: string;
}

const ROLE_TONE: Record<string, "ok" | "warn" | "neutral"> = {
  owner: "ok",
  admin: "warn",
  member: "neutral",
};

export default function TeamPage() {
  const team = useApi<{ members: Member[]; orgId: string | null; role: string }>("/api/team");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const members = team.data?.members ?? [];
  const canManage = team.data?.role === "owner" || team.data?.role === "admin";

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      await apiSend("/api/team", "POST", { email });
      setEmail("");
      setNotice(`Invite sent to ${email.trim().toLowerCase()}. They appear here once they accept.`);
      await team.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(member: Member) {
    setError("");
    try {
      await apiSend(`/api/team?id=${member.id}`, "DELETE");
      await team.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (team.loading) return <Spinner />;
  if (team.error) return <ErrorNote>{team.error}</ErrorNote>;

  return (
    <div>
      <PageHeader
        title="Team"
        subtitle="Everyone here can see and manage the brands, queue and connections of this workspace."
      />
      <div className="grid gap-4 md:grid-cols-2">
        <FadeIn>
          <Card className="glass-strong">
            <form onSubmit={invite} className="space-y-3">
              <CardTitle className="flex items-center gap-2">
                <UserPlus size={14} className="text-accent" /> Invite a teammate
              </CardTitle>
              {canManage ? (
                <>
                  <Field label="Email">
                    <Input
                      required
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="teammate@company.com"
                    />
                  </Field>
                  <ErrorNote>{error}</ErrorNote>
                  {notice ? (
                    <p className="rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-[12px] text-ok">
                      {notice}
                    </p>
                  ) : null}
                  <Button type="submit" disabled={busy} className="w-full">
                    {busy ? "Inviting…" : "Send invite"}
                  </Button>
                </>
              ) : (
                <p className="text-[11px] leading-relaxed text-muted">
                  Only owners and admins can invite teammates.
                </p>
              )}
            </form>
          </Card>
        </FadeIn>

        <div className="space-y-3">
          {members.length === 0 ? (
            <EmptyState title="No members yet" hint="Invite your first teammate from the form." />
          ) : (
            members.map((m, i) => (
              <motion.div
                key={m.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(i * 0.04, 0.3) }}
              >
                <Card className="glass-hover flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">
                      <Users size={13} className="mr-1.5 inline text-muted" aria-hidden />
                      {m.email || m.user_id.slice(0, 8)}
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted">joined {new Date(m.created_at).toLocaleDateString()}</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge tone={ROLE_TONE[m.role] ?? "neutral"}>{m.role}</Badge>
                    {canManage && m.role !== "owner" ? (
                      <Button size="sm" variant="danger" onClick={() => void remove(m)}>
                        <Trash2 size={13} />
                      </Button>
                    ) : null}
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
