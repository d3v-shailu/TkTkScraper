"use client";

import { motion } from "framer-motion";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Clapperboard, Mail } from "lucide-react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/controls";
import { ErrorNote } from "@/components/ui/feedback";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") || "/dashboard";
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const auth = supabaseBrowser().auth;
      const result =
        mode === "signin"
          ? await auth.signInWithPassword({ email, password })
          : await auth.signUp({ email, password });
      if (result.error) {
        setError(result.error.message);
        return;
      }
      if (mode === "signup" && !result.data.session) {
        setNotice("Check your inbox: confirm your email, then sign in.");
        return;
      }
      router.push(next);
      router.refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: [0.21, 0.6, 0.35, 1] }}
      className="glass-strong glass-sheen w-full max-w-sm rounded-3xl p-7"
    >
      <div className="flex items-center gap-2.5">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent to-accent-2 text-white shadow-lg shadow-accent/30">
          <Clapperboard size={16} />
        </span>
        <div>
          <h1 className="text-lg font-semibold leading-tight">
            {mode === "signin" ? "Sign in" : "Create account"}
          </h1>
          <p className="text-[11px] text-muted">ReelFlow</p>
        </div>
      </div>
      <p className="mt-4 text-xs leading-relaxed text-muted">
        Bring your own keys. Your data stays in your Supabase.
      </p>
      <form onSubmit={submit} className="mt-5 space-y-3">
        <Field label="Email">
          <Input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            autoComplete="email"
          />
        </Field>
        <Field label="Password" hint={mode === "signup" ? "At least 6 characters." : undefined}>
          <Input
            type="password"
            required
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "signin" ? "current-password" : "new-password"}
          />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        {notice ? (
          <div className="rounded-xl border border-ok/30 bg-ok/10 px-3 py-2 text-xs text-ok backdrop-blur-sm">
            {notice}
          </div>
        ) : null}
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Working…" : mode === "signin" ? "Sign in" : "Create account"}
        </Button>
      </form>
      <button
        type="button"
        className="mt-4 flex w-full items-center justify-center gap-1.5 text-center text-xs text-muted transition-colors hover:text-text"
        onClick={() => {
          setMode(mode === "signin" ? "signup" : "signin");
          setError("");
          setNotice("");
        }}
      >
        <Mail size={12} />
        {mode === "signin" ? "No account yet? Create one" : "Already have an account? Sign in"}
      </button>
    </motion.div>
  );
}

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center px-4">
      <Suspense fallback={null}>
        <LoginForm />
      </Suspense>
    </main>
  );
}
