"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  Activity,
  Clapperboard,
  CreditCard,
  Film,
  LayoutDashboard,
  Link2,
  LogOut,
  RotateCcw,
  Settings,
  UserRound,
  Users,
} from "lucide-react";
import { supabaseBrowser } from "@/lib/supabase/client";
import type { ReactNode } from "react";

const NAV = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/dashboard/queue", label: "Queue", icon: Film },
  { href: "/dashboard/profiles", label: "TikTok profiles", icon: UserRound },
  { href: "/dashboard/connections", label: "Connections", icon: Link2 },
  { href: "/dashboard/logs", label: "Logs", icon: Activity },
  { href: "/dashboard/team", label: "Team", icon: Users },
  { href: "/dashboard/billing", label: "Billing", icon: CreditCard },
  { href: "/dashboard/settings", label: "Settings", icon: Settings },
];

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  async function signOut() {
    await supabaseBrowser().auth.signOut();
    router.push("/login");
    router.refresh();
  }

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col px-3 py-5">
        <div className="glass-strong flex h-full flex-col rounded-2xl px-3 py-4">
          <div className="flex items-center gap-2 px-2 pb-6">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-accent to-accent-2 text-white shadow-lg shadow-accent/30">
              <Clapperboard size={15} />
            </span>
            <span className="text-sm font-semibold tracking-tight">ReelFlow</span>
          </div>
          <nav className="space-y-1">
            {NAV.map((item) => {
              const active =
                item.href === "/dashboard"
                  ? pathname === "/dashboard"
                  : pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`relative flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors ${
                    active ? "text-text" : "text-muted hover:text-text"
                  }`}
                >
                  {active ? (
                    <motion.span
                      layoutId="nav-active"
                      className="absolute inset-0 rounded-xl border border-accent/25 bg-accent/15 shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]"
                      transition={{ type: "spring", stiffness: 400, damping: 32 }}
                    />
                  ) : null}
                  <Icon size={15} className="relative z-10" />
                  <span className="relative z-10">{item.label}</span>
                </Link>
              );
            })}
          </nav>
          <div className="mt-auto space-y-1 border-t border-white/10 pt-3">
            <Link
              href="/onboarding"
              className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs text-muted transition-colors hover:bg-white/5 hover:text-text"
            >
              <RotateCcw size={13} />
              Run onboarding again
            </Link>
            <button
              type="button"
              onClick={signOut}
              className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-muted transition-colors hover:bg-err/10 hover:text-err"
            >
              <LogOut size={15} />
              Sign out
            </button>
          </div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-8 py-8">
        <motion.div
          key={pathname}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: "easeOut" }}
          className="mx-auto max-w-4xl"
        >
          {children}
        </motion.div>
      </main>
    </div>
  );
}
