"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AlertCircle, ArrowRight, Eye, EyeOff, FileClock, KeyRound, Loader2, Lock, ShieldCheck, Ship, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import LangSwitch from "@/components/LangSwitch";

function RouteMap() {
  const { t } = useI18n();
  // Koridor: Çıkış → Deniz → Mersin → Sınır → Suriye (RTL'de çizim yönü korunur: harita bir coğrafi temsil)
  const stops = [[30, t("origin_"), "KR · CN · IN"], [150, t("sea"), "ETA"], [270, t("port"), "TR"], [390, t("borderShort"), "Bab al-Hawa"], [510, t("syria"), "Aleppo · Damascus"]];
  return (
    <svg className="route" viewBox="-24 0 588 110" role="img" aria-label={stops.map((s) => s[1]).join(" → ")} dir="ltr">
      <path className="path" d="M30 46 C 90 10, 110 80, 150 46 S 230 20, 270 46 S 350 70, 390 46 S 470 22, 510 46"
        fill="none" stroke="#3b82f6" strokeWidth="2" />
      {stops.map(([x, label, sub], i) => (
        <g key={i}>
          <circle cx={x} cy="46" r={i === 2 ? 9 : 6} fill={i === 2 ? "#ea580c" : "#2563eb"} stroke="#0b1a33" strokeWidth="3" />
          <text x={x} y="82" textAnchor="middle" className="lbl">{label}</text>
          <text x={x} y="98" textAnchor="middle" className="lbl-sub">{sub}</text>
        </g>
      ))}
    </svg>
  );
}

export default function Login() {
  const { t } = useI18n();
  const router = useRouter();
  const [form, setForm] = useState({ username: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  const [caps, setCaps] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/auth/login", { method: "POST", body: form });
      router.replace("/");
    } catch (err) {
      setError(err.message);
      setForm((f) => ({ ...f, password: "" }));
      document.getElementById("password")?.focus();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <section className="login-hero" aria-hidden="false">
        <div className="brand">
          <div className="brand-mark"><Ship size={18} aria-hidden /></div>
          <div><b>{t("appName")}</b><small>{t("appSub")}</small></div>
        </div>
        <div>
          <h2>{t("heroTitle")}</h2>
          <p>{t("heroText")}</p>
          <RouteMap />
        </div>
        <div className="trust">
          <div><b><Lock size={14} aria-hidden />{t("trust1")}</b><span>{t("trust1d")}</span></div>
          <div><b><Users size={14} aria-hidden />{t("trust2")}</b><span>{t("trust2d")}</span></div>
          <div><b><FileClock size={14} aria-hidden />{t("trust3")}</b><span>{t("trust3d")}</span></div>
        </div>
      </section>

      <main className="login-panel">
        <LangSwitch />
        <form className="login-box" onSubmit={submit} noValidate>
          <h1>{t("welcome")}</h1>
          <p className="lead">{t("signInLead")}</p>
          <div className="form">
            <label htmlFor="username">{t("username")}
              <input id="username" className="input" value={form.username} autoComplete="username" required maxLength={50}
                autoFocus aria-invalid={!!error} onChange={(e) => setForm({ ...form, username: e.target.value })} />
            </label>
            <label htmlFor="password">{t("password")}
              <div className="pw">
                <input id="password" className="input" type={show ? "text" : "password"} value={form.password}
                  autoComplete="current-password" required maxLength={128} aria-invalid={!!error}
                  aria-describedby={error ? "login-error" : undefined}
                  onKeyUp={(e) => setCaps(e.getModifierState?.("CapsLock"))}
                  onChange={(e) => setForm({ ...form, password: e.target.value })} />
                <button type="button" onClick={() => setShow(!show)} aria-label={show ? t("hidePw") : t("showPw")} aria-pressed={show}>
                  {show ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </div>
            </label>
            {caps && <div className="hint warn" role="status"><KeyRound size={14} aria-hidden />{t("capsLock")}</div>}
            {error && (
              <div className="alert err" id="login-error" role="alert" style={{ margin: 0 }}>
                <AlertCircle size={17} aria-hidden /><span>{error}</span>
              </div>
            )}
            <button className="btn primary" style={{ minHeight: 44 }} disabled={busy || !form.username || !form.password}>
              {busy ? <><Loader2 size={17} className="spin" aria-hidden />{t("signingIn")}</> : <>{t("login")}<ArrowRight size={17} className="flip" aria-hidden /></>}
            </button>
          </div>
          <div className="login-foot">
            <ShieldCheck size={16} aria-hidden style={{ flex: "none", color: "var(--color-success)" }} />
            <span>{t("secureNote")}</span>
          </div>
        </form>
      </main>
    </div>
  );
}
