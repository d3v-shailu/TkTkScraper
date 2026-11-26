import type { HTMLAttributes } from "react";

const TONES = {
  neutral: "glass-chip text-muted",
  ok: "bg-ok/10 text-ok border border-ok/30 backdrop-blur-sm",
  warn: "bg-warn/10 text-warn border border-warn/30 backdrop-blur-sm",
  err: "bg-err/10 text-err border border-err/30 backdrop-blur-sm",
  accent: "bg-accent/15 text-accent border border-accent/30 backdrop-blur-sm",
} as const;

export type Tone = keyof typeof TONES;

export function Badge({
  tone = "neutral",
  className = "",
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${TONES[tone]} ${className}`}
      {...props}
    />
  );
}

const PLATFORM_TONE: Record<string, Tone> = {
  uploaded: "ok",
  pending: "neutral",
  failed: "err",
  skipped: "warn",
  uploading: "accent",
};

export function StatusChip({ status }: { status: string }) {
  return <Badge tone={PLATFORM_TONE[status] ?? "neutral"}>{status}</Badge>;
}
