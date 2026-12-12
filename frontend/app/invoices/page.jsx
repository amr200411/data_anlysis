"use client";
import Link from "next/link";
import { useState } from "react";
import { Plus } from "lucide-react";
import Shell, { canWrite, useUser } from "@/components/Shell";
import { DataTable, ExportBtn, Field, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { today, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

function NewInvoice({ onDone }) {
  const { t } = useI18n();
  const user = useUser();
  const { data: lk } = useApi("/lookups");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ client_id: "", shipment_id: "", invoice_date: today(), currency: "USD", amount_original: "", payment_terms_days: 30 });
  const [msg, setMsg] = useState({});
  if (!canWrite(user)) return null;
  if (!open) return <button className="btn primary small" onClick={() => setOpen(true)}><Plus size={15} aria-hidden />{t("newInvoice")}</button>;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    try {
      const r = await api("/invoices", { method: "POST", body: { ...f, client_id: Number(f.client_id), shipment_id: Number(f.shipment_id),
        amount_original: Number(f.amount_original), payment_terms_days: Number(f.payment_terms_days) } });
      setMsg({ ok: `SALE-${r.id}: ${usd(r.amount_usd, 2)}${r.credit_applied_usd ? ` · ${t("credit")}: ${usd(r.credit_applied_usd, 2)}` : ""}` });
      onDone();
    } catch (e) { setMsg({ error: e.message }); }
  };
  return (
    <div className="card mb">
      <h3>{t("newInvoice")}</h3>
      <div className="form">
        <Field label={t("client")}>
          <select value={f.client_id} onChange={set("client_id")}>
            <option value="">—</option>
            {lk?.parties.filter((p) => p.is_client).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
        <Field label={t("shipment")}>
          <select value={f.shipment_id} onChange={set("shipment_id")}>
            <option value="">—</option>
            {lk?.shipments.map((s) => <option key={s.id} value={s.id}>{s.ref_code}</option>)}
          </select>
        </Field>
        <Field label={t("date")}><input className="input" type="date" value={f.invoice_date} onChange={set("invoice_date")} /></Field>
        <Field label={t("currency")}>
          <select value={f.currency} onChange={set("currency")}>{["USD", "TRY", "EUR", "SYP"].map((c) => <option key={c}>{c}</option>)}</select>
        </Field>
        <Field label={t("amount")}><input className="input" type="number" min="0" value={f.amount_original} onChange={set("amount_original")} /></Field>
        <Field label={t("terms")}><input className="input" type="number" min="0" max="365" value={f.payment_terms_days} onChange={set("payment_terms_days")} /></Field>
        <div className="actions">
          <button className="btn primary" onClick={save}>{t("save")}</button>
          <button className="btn" onClick={() => { setOpen(false); setMsg({}); }}>{t("cancel")}</button>
        </div>
      </div>
      <Msg {...msg} />
    </div>
  );
}

export default function Invoices() {
  const { t, v } = useI18n();
  const { data, reload } = useApi("/invoices");
  const { data: ageing, reload: reloadAgeing } = useApi("/reports/ageing");
  const [status, setStatus] = useState("open");
  const rows = (data || []).filter((r) => status === "all" || (status === "open" ? r.balance_usd > 0.005 : r.balance_usd <= 0.005));
  const buckets = ["Not due", "1-30", "31-60", "61-90", "90+"];
  return (
    <Shell title={t("invoices")}>
      <NewInvoice onDone={() => { reload(); reloadAgeing(); }} />
      <div className="card mb">
        <h3>{t("chaseList")}</h3>
        <DataTable rows={ageing?.chase_list} searchable={false} pageSize={20} columns={[
          { key: "client", label: t("client") },
          ...buckets.map((b) => ({ key: b, label: v(b), type: "usd" })),
          { key: "total", label: t("total"), type: "usd" },
        ]} />
      </div>
      <div className="card">
        <div className="tabs" role="tablist">
          {[["open", t("openReceivables")], ["settled", v("Settled")], ["all", t("all")]].map(([k, l]) => (
            <button key={k} role="tab" aria-selected={status === k} onClick={() => setStatus(k)}>{l}</button>
          ))}
        </div>
        <DataTable rows={data ? rows : null} tools={<ExportBtn name="invoices" />} columns={[
          { key: "invoice_ref", label: t("reference") },
          { key: "invoice_date", label: t("date") },
          { key: "client", label: t("client"), render: (x, r) => <Link href={`/contacts/${r.client_id}`}>{x}</Link> },
          { key: "shipment_ref", label: t("shipment"), render: (x, r) => <Link href={`/shipments/${r.shipment_id}`}>{x}</Link> },
          { key: "currency", label: t("currency") },
          { key: "amount_original", label: t("amount"), type: "num", digits: 2 },
          { key: "fx_rate", label: t("fx"), type: "num", digits: 2 },
          { key: "amount_usd", label: t("amountUsd"), type: "usd" },
          { key: "amount_paid_usd", label: t("paid"), type: "usd" },
          { key: "balance_usd", label: t("balance"), type: "usd" },
          { key: "due_date", label: t("dueDate") },
          { key: "days_overdue", label: t("daysOverdue"), type: "num" },
          { key: "settlement_status", label: t("status"), type: "badge" },
          { key: "ageing_bucket", label: t("bucket"), type: "badge" },
        ]} />
      </div>
    </Shell>
  );
}
