"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import {
  ArrowLeftRight, BarChart3, CalendarDays, Landmark, LayoutDashboard, LogOut, Menu, ReceiptText,
  ShieldCheck, Ship, Sparkles, Users, Wallet,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import LangSwitch from "./LangSwitch";

const UserCtx = createContext(null);
export const useUser = () => useContext(UserCtx);
export const canWrite = (u) => u && (u.role === "admin" || u.role === "accountant");

const NAV = [
  ["navOps", [["/", "dashboard", LayoutDashboard], ["/shipments", "shipments", Ship], ["/contacts", "contacts", Users]]],
  ["navFinance", [["/invoices", "invoices", ReceiptText], ["/payments", "payments", ArrowLeftRight],
    ["/cash", "cash", Wallet], ["/loans", "loans", Landmark]]],
  ["navInsight", [["/reports", "reports", BarChart3], ["/ai", "ai", Sparkles]]],
  ["navSystem", [["/admin", "admin", ShieldCheck, "admin"]]],
];

function AsOf() {
  const { t } = useI18n();
  const [d, setD] = useState(null);
  useEffect(() => { api("/reports/kpis").then((k) => setD(k.as_of)).catch(() => {}); }, []);
  if (!d) return null;
  return <span className="chip asof"><CalendarDays size={14} aria-hidden />{t("asOf")}: <b>{d}</b></span>;
}

export default function Shell({ title, children, actions }) {
  const { t, v } = useI18n();
  const path = usePathname();
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    api("/auth/me").then(setUser).catch(() => router.replace("/login"));
  }, [router]);
  useEffect(() => setOpen(false), [path]);
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const logout = async () => {
    try { await api("/auth/logout", { method: "POST" }); } catch {}
    router.replace("/login");
  };

  if (!user) {
    return (
      <div className="shell" aria-busy="true">
        <aside className="side" />
        <div className="content"><div className="skeleton" style={{ height: 28, width: 240, marginBottom: 24 }} />
          <div className="grid g4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 92 }} />)}</div>
        </div>
      </div>
    );
  }
  const isActive = (href) => (href === "/" ? path === "/" : path.startsWith(href));
  const initials = (user.full_name || user.username).split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();

  return (
    <UserCtx.Provider value={user}>
      <a href="#main" className="skip">{t("skip")}</a>
      <div className="shell">
        <aside className={`side ${open ? "open" : ""}`} aria-label={t("menu")}>
          <div className="brand">
            <div className="brand-mark"><Ship size={18} aria-hidden /></div>
            <div><b>{t("appName")}</b><small>{t("appSub")}</small></div>
          </div>
          <nav className="nav">
            {NAV.map(([group, items]) => {
              const visible = items.filter((n) => !n[3] || n[3] === user.role);
              if (!visible.length) return null;
              return (
                <div key={group} className="nav-group">
                  <div className="nav-label">{t(group)}</div>
                  {visible.map(([href, key, Icon]) => (
                    <Link key={href} href={href} aria-current={isActive(href) ? "page" : undefined}>
                      <Icon size={18} aria-hidden />{t(key)}
                    </Link>
                  ))}
                </div>
              );
            })}
          </nav>
          <div className="side-foot"><ShieldCheck size={14} aria-hidden />JWT · RBAC · Audit</div>
        </aside>
        <div className={`scrim ${open ? "open" : ""}`} onClick={() => setOpen(false)} aria-hidden />

        <div className="main">
          <header className="top">
            <div className="top-title">
              <button className="btn ghost icon menu-btn" onClick={() => setOpen(true)} aria-label={t("menu")} aria-expanded={open}>
                <Menu size={20} />
              </button>
              <h1>{title}</h1>
            </div>
            <div className="right">
              {actions}
              <AsOf />
              <LangSwitch />
              <div className="user">
                <span className="avatar" aria-hidden>{initials}</span>
                <span className="user-meta"><b>{user.full_name || user.username}</b><span>{v(user.role)}</span></span>
              </div>
              <button className="btn ghost icon" onClick={logout} aria-label={t("logout")} title={t("logout")}>
                <LogOut size={18} className="flip" />
              </button>
            </div>
          </header>
          <main id="main" className="content" tabIndex={-1}>{children}</main>
        </div>
      </div>
    </UserCtx.Provider>
  );
}
