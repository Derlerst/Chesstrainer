"use client";

import clsx from "clsx";
import {
  BarChart3,
  BookOpen,
  Bot,
  Brain,
  Castle,
  Crown,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Microscope,
  Settings,
  Swords,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Spinner } from "@/components/ui";
import { api, type User } from "@/lib/api";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/games", label: "Moje partie", icon: ListChecks },
  { href: "/games?analysed=true", label: "Analiza partii", icon: Microscope, match: /^\/games\/[0-9a-f-]{36}/ },
  { href: "/soon/training", label: "Trening", icon: Brain, stage: 2 },
  { href: "/soon/openings", label: "Debiuty", icon: BookOpen, stage: 3 },
  { href: "/soon/middlegame", label: "Gra środkowa", icon: Swords, stage: 3 },
  { href: "/soon/endgames", label: "Końcówki", icon: Castle, stage: 3 },
  { href: "/soon/stats", label: "Statystyki", icon: BarChart3, stage: 4 },
  { href: "/soon/coach", label: "Mój trener AI", icon: Bot, stage: 2 },
  { href: "/settings", label: "Ustawienia i integracje", icon: Settings },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    api<User>("/api/auth/me")
      .then(setUser)
      .catch(() => router.replace("/login"));
  }, [router]);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    router.replace("/login");
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-border bg-panel px-3 py-4 md:flex">
        <div className="mb-6 flex items-center gap-2 px-2">
          <Crown className="h-5 w-5 text-accent" />
          <span className="font-semibold">Chesstrainer</span>
        </div>
        <nav className="flex-1 space-y-0.5">
          {NAV.map((item) => {
            const active = item.match ? item.match.test(pathname) : pathname === item.href.split("?")[0];
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={clsx(
                  "flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm transition-colors",
                  active ? "bg-panel2 text-fg" : "text-muted hover:bg-panel2 hover:text-fg",
                )}
              >
                <Icon className="h-4 w-4" />
                <span className="flex-1">{item.label}</span>
                {item.stage && <span className="text-[10px] text-muted">etap {item.stage}</span>}
              </Link>
            );
          })}
        </nav>
        <button onClick={logout} className="flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm text-muted hover:bg-panel2">
          <LogOut className="h-4 w-4" /> Wyloguj ({user.email})
        </button>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-1 overflow-x-auto border-b border-border bg-panel px-3 py-2 md:hidden">
          {NAV.filter((n) => !n.stage).map((item) => (
            <Link key={item.href} href={item.href} className="whitespace-nowrap rounded-md px-2 py-1 text-xs text-muted">
              {item.label}
            </Link>
          ))}
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 md:p-8">{children}</main>
      </div>
    </div>
  );
}
