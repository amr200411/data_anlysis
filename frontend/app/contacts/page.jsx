"use client";
import Link from "next/link";
import { useState } from "react";
import { Plus } from "lucide-react";
import Shell, { canWrite, useUser } from "@/components/Shell";
import { DataTable, ExportBtn, Field, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const EMPTY = { name: "", phone: "", country: "Syria", city: "", is_client: true, is_vendor: false, is_financier: false,
  default_currency: "USD", collection_policy: "standard", credit_limit_usd: 0, relationship_since: "" };

function NewContact({ onDone }) {
  const { t, v } = useI18n();
  const user = useUser();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState(EMPTY);
  const [err, setErr] = useState(null);
  if (!canWrite(user)) return null;
  if (!open) return <button className="btn primary small" onClick={() => setOpen(true)}><Plus size={15} aria-hidden />{t("new")}</button>;
  const save = async () => {
    try {
      await api("/contacts", { method: "POST", body: { ...f, credit_limit_usd: Number(f.credit_limit_usd) } });
      setOpen(false); setF(EMPTY); onDone();
    } catch (e) { setErr(e.message); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  return (
    <div className="card mb" style={{ width: "100%" }}>
      <div className="form">
        <Field label={t("name")}><input className="input" value={f.name} onChange={set("name")} /></Field>
        <Field label={t("phone")}><input className="input" value={f.phone} onChange={set("phone")} /></Field>
        <Field label={t("country")}><input className="input" value={f.country} onChange={set("country")} /></Field>
        <Field label={t("city")}><input className="input" value={f.city} onChange={set("city")} /></Field>
        <Field label={t("policy")}>
          <select value={f.collection_policy} onChange={set("collection_policy")}>
            {["standard", "relationship", "no_chase"].map((p) => <option key={p} value={p}>{v(p)}</option>)}
          </select>
        </Field>
        <Field label={t("creditLimit")}><input className="input" type="number" min="0" value={f.credit_limit_usd} onChange={set("credit_limit_usd")} /></Field>
        <Field label={t("currency")}>
          <select value={f.default_currency} onChange={set("default_currency")}>
            {["USD", "TRY", "EUR", "SYP"].map((c) => <option key={c}>{c}</option>)}
          </select>
        </Field>
        <div style={{ display: "flex", gap: 12 }}>
          {["is_client", "is_vendor", "is_financier"].map((k) => (
            <label key={k} className="check">
              <input type="checkbox" checked={f[k]} onChange={set(k)} />{t(k.slice(3))}
            </label>
          ))}
        </div>
        <div className="actions">
          <button className="btn primary" onClick={save}>{t("save")}</button>
          <button className="btn" onClick={() => setOpen(false)}>{t("cancel")}</button>
        </div>
      </div>
      <Msg error={err} />
    </div>
  );
}

export default function Contacts() {
  const { t } = useI18n();
  const { data, reload } = useApi("/contacts");
  const [type, setType] = useState("client");
  const rows = (data || []).filter((r) => type === "all" || r.type === type);
  return (
    <Shell title={t("contacts")}>
      <NewContact onDone={reload} />
      <div className="card">
        <div className="tabs" role="tablist">
          {["client", "vendor", "financier", "all"].map((x) => (
            <button key={x} role="tab" aria-selected={type === x} onClick={() => setType(x)}>{t(x)}</button>
          ))}
        </div>
        <DataTable rows={data ? rows : null} tools={<ExportBtn name="accounts" />} columns={[
          { key: "counterparty", label: t("name"), render: (x, r) => <Link href={`/contacts/${r.party_id}`}>{x}</Link> },
          { key: "type", label: t("type"), type: "badge" },
          { key: "country", label: t("country") },
          { key: "city", label: t("city") },
          { key: "collection_policy", label: t("policy"), type: "badge" },
          { key: "credit_limit_usd", label: t("creditLimit"), type: "usd" },
          { key: "total_debit_usd", label: t("debit"), type: "usd" },
          { key: "total_credit_usd", label: t("credit"), type: "usd" },
          { key: "balance_usd", label: t("balance"), type: "usd" },
          { key: "position", label: t("position"), type: "badge" },
          { key: "over_credit_limit_usd", label: t("overLimit"), type: "usd" },
        ]} />
      </div>
    </Shell>
  );
}
