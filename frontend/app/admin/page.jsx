"use client";
import { useState } from "react";
import Shell from "@/components/Shell";
import { DataTable, Field, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function Admin() {
  const { t, v } = useI18n();
  const { data: users, reload } = useApi("/users");
  const { data: log, reload: reloadLog } = useApi("/audit?limit=500");
  const [f, setF] = useState({ username: "", full_name: "", password: "", role: "viewer" });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState({});
  const [pwMsg, setPwMsg] = useState({});

  const act = async (fn, setter = setMsg) => {
    try { await fn(); setter({ ok: t("saved") }); reload(); reloadLog(); } catch (e) { setter({ error: e.message }); }
  };

  return (
    <Shell title={t("admin")}>
      <div className="grid g2 mb">
        <div className="card">
          <h3>{t("newUser")}</h3>
          <div className="form">
            <Field label={t("username")}><input className="input" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
            <Field label={t("fullName")}><input className="input" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
            <Field label={t("password")}><input className="input" type="password" autoComplete="new-password" value={f.password}
              onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
            <Field label={t("role")}>
              <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>
                {["viewer", "accountant", "admin"].map((r) => <option key={r} value={r}>{v(r)}</option>)}
              </select>
            </Field>
            <button className="btn primary" onClick={() => act(async () => {
              await api("/users", { method: "POST", body: f }); setF({ username: "", full_name: "", password: "", role: "viewer" });
            })}>{t("save")}</button>
          </div>
          <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>{t("pwRule")}</div>
          <Msg {...msg} />
        </div>
        <div className="card">
          <h3>{t("changePassword")}</h3>
          <div className="form">
            <Field label={t("currentPassword")}><input className="input" type="password" autoComplete="current-password" value={pw.current_password}
              onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label={t("newPassword")}><input className="input" type="password" autoComplete="new-password" value={pw.new_password}
              onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <button className="btn primary" onClick={() => act(async () => {
              await api("/auth/change-password", { method: "POST", body: pw });
              window.location.href = "/login";
            }, setPwMsg)}>{t("save")}</button>
          </div>
          <Msg {...pwMsg} />
        </div>
      </div>

      <div className="card mb">
        <h3>{t("users")}</h3>
        <DataTable rows={users} searchable={false} columns={[
          { key: "username", label: t("username") },
          { key: "full_name", label: t("fullName") },
          { key: "role", label: t("role"), render: (x, r) => (
            <select value={x} onChange={(e) => act(() => api(`/users/${r.id}`, { method: "PATCH", body: { role: e.target.value } }))}>
              {["viewer", "accountant", "admin"].map((o) => <option key={o} value={o}>{v(o)}</option>)}
            </select>) },
          { key: "is_active", label: t("active"), render: (x, r) => (
            <input type="checkbox" checked={x} onChange={(e) => act(() => api(`/users/${r.id}`, { method: "PATCH", body: { is_active: e.target.checked } }))} />) },
          { key: "locked", label: t("locked"), render: (x, r) => x
            ? <button className="btn small" onClick={() => act(() => api(`/users/${r.id}`, { method: "PATCH", body: { unlock: true } }))}>{t("unlock")}</button>
            : "" },
          { key: "created_at", label: t("date"), render: (x) => x?.slice(0, 16).replace("T", " ") },
        ]} />
      </div>

      <div className="card">
        <h3>{t("auditLog")}</h3>
        <DataTable rows={log} columns={[
          { key: "ts", label: t("date"), render: (x) => x?.slice(0, 19).replace("T", " ") },
          { key: "username", label: t("user") },
          { key: "action", label: t("action") },
          { key: "entity", label: t("type") },
          { key: "entity_id", label: "#" },
          { key: "detail", label: t("details") },
          { key: "ip", label: t("ip") },
          { key: "success", label: t("result"), render: (x) => <span className={`badge ${x ? "good" : "bad"}`}>{x ? "OK" : "FAIL"}</span> },
        ]} />
      </div>
    </Shell>
  );
}
