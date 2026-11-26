"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  Clapperboard,
  Cloud,
  KeyRound,
  Lock,
  Play,
  Sparkles,
} from "lucide-react";
import { FadeIn } from "@/components/ui/feedback";
import { FacebookIcon, InstagramIcon, YoutubeIcon } from "@/components/ui/brand-icons";

const rise = {
  hidden: { opacity: 0, y: 24 },
  show: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.55, delay: 0.08 * i, ease: [0.21, 0.6, 0.35, 1] as const },
  }),
};

function GlowOrb({ className }: { className: string }) {
  return (
    <motion.div
      aria-hidden
      className={`pointer-events-none absolute rounded-full blur-3xl ${className}`}
      animate={{ scale: [1, 1.15, 1], opacity: [0.35, 0.55, 0.35] }}
      transition={{ duration: 9, repeat: Infinity, ease: "easeInOut" }}
    />
  );
}

function PipelineCard({
  step,
  title,
  body,
  icon,
}: {
  step: string;
  title: string;
  body: string;
  icon: React.ReactNode;
}) {
  return (
    <motion.div
      variants={rise}
      initial="hidden"
      whileInView="show"
      viewport={{ once: true, margin: "-80px" }}
      className="glass glass-hover glass-sheen group relative overflow-hidden rounded-2xl p-6"
    >
      <div className="absolute -right-8 -top-8 h-24 w-24 rounded-full bg-accent/15 blur-2xl opacity-0 transition-opacity group-hover:opacity-100" />
      <div className="flex items-center gap-3">
        <span className="grid h-10 w-10 place-items-center rounded-xl border border-accent/25 bg-accent/15 text-accent shadow-[inset_0_1px_0_rgba(255,255,255,0.15)]">
          {icon}
        </span>
        <span className="text-xs font-medium uppercase tracking-widest text-muted">{step}</span>
      </div>
      <h3 className="mt-4 text-lg font-semibold">{title}</h3>
      <p className="mt-2 text-sm leading-relaxed text-muted">{body}</p>
    </motion.div>
  );
}

const FEATURES = [
  { icon: <KeyRound className="h-5 w-5" />, title: "Bring your own keys", body: "Apify, OpenRouter or NVIDIA, and your own platform tokens. Nothing is shared, nothing is pooled." },
  { icon: <Lock className="h-5 w-5" />, title: "Encrypted at rest", body: "Every token is sealed with AES-256-GCM, bound to its own row id. Keys rotate without downtime." },
  { icon: <Cloud className="h-5 w-5" />, title: "Supabase inside", body: "Auth, database with row-level security and storage — one project, no extra servers to run." },
  { icon: <Sparkles className="h-5 w-5" />, title: "Smart queue", body: "Daily caps, minimum gaps and timezones enforced atomically in SQL — not in someone's cron job." },
] as const;

const STEPS = [
  { label: "Scrape", sub: "Apify actor", icon: Clapperboard },
  { label: "Describe", sub: "AI titles + text", icon: Sparkles },
  { label: "Publish", sub: "YT · IG · FB", icon: Play },
];

export default function Landing({ loggedIn }: { loggedIn: boolean }) {
  const reduce = useReducedMotion();
  return (
    <main className="relative min-h-screen overflow-hidden">
      {/* local accent glow on top of the global aurora */}
      <div aria-hidden className="absolute inset-0 -z-[5]">
        <GlowOrb className="left-[-10%] top-[-20%] h-[420px] w-[420px] bg-accent/20" />
        <GlowOrb className="right-[-15%] top-[10%] h-[380px] w-[380px] bg-accent-2/15" />
      </div>

      {/* glass nav */}
      <FadeIn className="sticky top-0 z-40">
        <nav className="mx-auto mt-4 flex max-w-6xl items-center justify-between rounded-2xl glass-strong px-5 py-3">
          <span className="flex items-center gap-2 text-lg font-semibold tracking-tight">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-accent to-accent-2 text-white shadow-lg shadow-accent/30">
              <Clapperboard className="h-4 w-4" />
            </span>
            ReelFlow
          </span>
          <div className="flex items-center gap-3">
            <a href="#how" className="hidden text-sm text-muted transition-colors hover:text-text sm:block">How it works</a>
            <a href="#features" className="hidden text-sm text-muted transition-colors hover:text-text sm:block">Features</a>
            <Link
              href={loggedIn ? "/dashboard" : "/login"}
              className="btn-glass inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium text-white"
            >
              {loggedIn ? "Open dashboard" : "Sign in"}
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </nav>
      </FadeIn>

      {/* hero */}
      <section className="mx-auto max-w-6xl px-6 pb-24 pt-20 text-center sm:pt-28">
        <motion.div variants={rise} initial="hidden" animate="show" custom={0}>
          <span className="glass-chip inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs text-muted">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ok" />
            Open source · self-hosted · bring your own keys
          </span>
        </motion.div>
        <motion.h1
          variants={rise}
          initial="hidden"
          animate="show"
          custom={1}
          className="mx-auto mt-7 max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-6xl"
        >
          Turn TikTok profiles into a{" "}
          <span className="text-gradient">publishing machine</span>
        </motion.h1>
        <motion.p
          variants={rise}
          initial="hidden"
          animate="show"
          custom={2}
          className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-muted sm:text-lg"
        >
          ReelFlow scrapes the profiles you follow, writes titles and descriptions with AI,
          and publishes to YouTube, Instagram and Facebook on a schedule you control.
        </motion.p>
        <motion.div
          variants={rise}
          initial="hidden"
          animate="show"
          custom={3}
          className="mt-10 flex flex-wrap items-center justify-center gap-4"
        >
          <Link
            href={loggedIn ? "/dashboard" : "/login"}
            className="btn-glass group inline-flex items-center gap-2 rounded-xl px-6 py-3 text-sm font-medium text-white"
          >
            {loggedIn ? "Open dashboard" : "Start free"}
            <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
          </Link>
          <a
            href="#how"
            className="btn-glass-soft inline-flex items-center gap-2 rounded-xl px-6 py-3 text-sm font-medium"
          >
            <Clapperboard className="h-4 w-4" />
            See how it works
          </a>
        </motion.div>

        {/* animated pipeline strip */}
        <motion.div
          initial={{ opacity: 0, y: 32 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.45, ease: [0.21, 0.6, 0.35, 1] }}
          className="mx-auto mt-16 flex max-w-3xl flex-col items-stretch gap-3 sm:flex-row sm:items-center"
        >
          {STEPS.map((s, i) => {
            const Icon = s.icon;
            return (
              <div key={s.label} className="flex flex-1 items-center gap-3">
                <div
                  className={`glass glass-hover flex flex-1 items-center gap-3 rounded-2xl px-4 py-3 text-left ${reduce ? "" : "motion-safe:animate-pulse"} [animation-duration:3s]`}
                  style={{ animationDelay: `${i}s` }}
                >
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-accent/25 bg-accent/12 text-accent">
                    <Icon size={15} />
                  </span>
                  <span>
                    <span className="block text-sm font-medium">{s.label}</span>
                    <span className="block text-xs text-muted">{s.sub}</span>
                  </span>
                </div>
                {i < 2 ? <ArrowRight className="hidden h-4 w-4 shrink-0 text-muted sm:block" /> : null}
              </div>
            );
          })}
        </motion.div>
      </section>

      {/* how it works */}
      <section id="how" className="mx-auto max-w-6xl px-6 py-20">
        <FadeIn>
          <h2 className="text-center text-2xl font-semibold tracking-tight sm:text-3xl">
            Three cycles. <span className="text-gradient">Zero babysitting.</span>
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-center text-sm text-muted">
            The worker runs scrape → describe → upload on a loop. The database owns the queue,
            the caps and the retries.
          </p>
        </FadeIn>
        <div className="mt-12 grid gap-5 md:grid-cols-3">
          <PipelineCard step="Step 1" title="Scrape on schedule" icon={<Clapperboard className="h-5 w-5" />}
            body="Each active TikTok profile is scraped via your Apify actor when it comes due. New videos are deduplicated and enqueued by the database." />
          <PipelineCard step="Step 2" title="Describe with AI" icon={<Sparkles className="h-5 w-5" />}
            body="Your chosen model writes a title and description per video, following each profile's theme and your rate limit. Fallback model included." />
          <PipelineCard step="Step 3" title="Publish everywhere" icon={<Play className="h-5 w-5" />}
            body="When the account's window opens — daily cap, minimum gap, right timezone — the video is downloaded once and pushed to every enabled platform." />
        </div>
      </section>

      {/* features */}
      <section id="features" className="mx-auto max-w-6xl px-6 py-10">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f, i) => (
            <motion.div
              key={f.title}
              variants={rise}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-60px" }}
              custom={i}
              className="glass glass-hover rounded-2xl p-5"
            >
              <span className="grid h-9 w-9 place-items-center rounded-lg border border-accent/25 bg-accent/12 text-accent">
                {f.icon}
              </span>
              <h3 className="mt-3 text-sm font-semibold">{f.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{f.body}</p>
            </motion.div>
          ))}
        </div>
      </section>

      {/* platforms + CTA */}
      <section className="mx-auto max-w-6xl px-6 pb-24 pt-16">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-80px" }}
          transition={{ duration: 0.6 }}
          className="glass-strong glass-sheen relative overflow-hidden rounded-3xl p-10 text-center sm:p-14"
        >
          <GlowOrb className="left-1/2 top-[-60px] h-56 w-56 -translate-x-1/2 bg-accent/25" />
          <div className="relative">
            <div className="flex items-center justify-center gap-6 text-muted">
              <YoutubeIcon className="h-6 w-6" />
              <InstagramIcon className="h-6 w-6" />
              <FacebookIcon className="h-6 w-6" />
            </div>
            <h2 className="mt-6 text-2xl font-semibold tracking-tight sm:text-3xl">
              Your content, on schedule, everywhere.
            </h2>
            <p className="mx-auto mt-3 max-w-md text-sm text-muted">
              Set it up once — profiles, themes, posting windows — and let the worker do the rest.
            </p>
            <Link
              href={loggedIn ? "/dashboard" : "/login"}
              className="btn-glass mt-8 inline-flex items-center gap-2 rounded-xl px-6 py-3 text-sm font-medium text-white"
            >
              {loggedIn ? "Open dashboard" : "Sign in to get started"}
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </motion.div>
      </section>

      <footer className="border-t border-white/10 py-8 text-center text-xs text-muted">
        ReelFlow · MIT licensed · bring your own keys, keep your data
      </footer>
    </main>
  );
}
