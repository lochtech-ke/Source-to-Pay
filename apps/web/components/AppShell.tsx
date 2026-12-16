"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bot,
  Building2,
  CheckCircle2,
  CreditCard,
  FileCheck2,
  FileText,
  KeyRound,
  LayoutDashboard,
  Menu,
  Scale,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  UserCircle2,
  Users,
} from "lucide-react";
import { apiFetch, clearStoredToken, getStoredToken, loginDemo } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/procurement", label: "Procurement", icon: ShoppingCart },
  { href: "/suppliers", label: "Suppliers", icon: Users },
  { href: "/purchase-orders", label: "Purchase Orders", icon: FileText },
  { href: "/invoices", label: "Invoices", icon: FileCheck2 },
  { href: "/payments", label: "Payments", icon: CreditCard },
  { href: "/agents", label: "Agents", icon: Bot },
  { href: "/mandates", label: "Authority & Mandates", icon: KeyRound },
  { href: "/policies", label: "Policies", icon: ShieldCheck },
  { href: "/risk", label: "Risk & Compliance", icon: ShieldAlert },
  { href: "/reconciliation", label: "Reconciliation", icon: Scale },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/audit", label: "Audit", icon: Activity },
  { href: "/administration", label: "Administration", icon: Building2 },
  { href: "/profile", label: "My Profile", icon: UserCircle2 },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [orgSlug, setOrgSlug] = useState("savannah-demo-ke");
  const [email, setEmail] = useState("admin@savannah-demo.co.ke");
  const [password, setPassword] = useState("DemoAdminPass!2026");
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    const tok = getStoredToken();
    if (!tok) return;
    apiFetch<{ email?: string; actor_type: string }>("/auth/me")
      .then((me) => setUserEmail(me.email || me.actor_type))
      .catch(() => {
        clearStoredToken();
        setUserEmail(null);
      });
  }, []);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setAuthError(null);
    try {
      await loginDemo(orgSlug, email, password);
      const me = await apiFetch<{ email?: string }>("/auth/me");
      setUserEmail(me.email || "authenticated");
      window.location.reload();
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Login failed");
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside
        className={`flex flex-col border-r border-slate-200 bg-slate-950 text-slate-100 transition-all ${
          collapsed ? "w-16" : "w-64"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-800 px-3">
          {!collapsed && (
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-sky-400" />
              <span className="text-sm font-semibold tracking-wide">PROCURA</span>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label="Toggle navigation"
            className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <Menu className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto p-2">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 rounded-lg px-2.5 py-2 text-xs font-medium transition ${
                  active
                    ? "bg-sky-600 text-white"
                    : "text-slate-300 hover:bg-slate-900 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        {!collapsed && (
          <div className="border-t border-slate-800 p-3 text-[11px] text-slate-400">
            <div>Market: Kenya (KES / USD)</div>
            <div className="mt-0.5 text-amber-400">Rail: Local Sandbox Simulator</div>
          </div>
        )}
      </aside>

      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-6">
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold text-slate-900">
              Enterprise Financial &amp; Procurement Operations
            </span>
            <span className="rounded bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800 border border-amber-200">
              Sandbox Payment Mode
            </span>
          </div>

          <div className="flex items-center gap-3">
            {userEmail ? (
              <div className="flex items-center gap-2 text-xs">
                <Link
                  href="/profile"
                  className="rounded-full bg-slate-100 px-3 py-1 font-medium text-slate-700 hover:bg-slate-200"
                >
                  {userEmail}
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    clearStoredToken();
                    setUserEmail(null);
                  }}
                  className="rounded border border-slate-200 px-2.5 py-1 text-slate-600 hover:bg-slate-50"
                >
                  Sign out
                </button>
              </div>
            ) : (
              <span className="text-xs text-slate-500">Not signed in</span>
            )}
          </div>
        </header>

        <main className="flex-1 p-6">
          {!userEmail ? (
            <div className="mx-auto mt-10 max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">Sign in to Procura</h2>
              <p className="mt-1 text-xs text-slate-500">
                Use your organisation credentials or the seeded Kenya demonstration tenant.
              </p>
              <form onSubmit={handleLogin} className="mt-4 space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Organisation Slug</label>
                  <input
                    value={orgSlug}
                    onChange={(e) => setOrgSlug(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Email</label>
                  <input
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Password</label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                {authError && <p className="text-xs text-rose-600">{authError}</p>}
                <button
                  type="submit"
                  className="w-full rounded-lg bg-slate-900 py-2 text-sm font-medium text-white hover:bg-slate-800"
                >
                  Sign In
                </button>
              </form>
            </div>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}
