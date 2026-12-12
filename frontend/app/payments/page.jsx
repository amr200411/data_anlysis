"use client";
import Link from "next/link";
import { useState } from "react";
import Shell, { canWrite, useUser } from "@/components/Shell";
import { DataTable, ExportBtn, Field, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { today, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

const KIND_FILTER = { client_receipt: "is_client", vendor_payment: "is_vendor", loan_repayment: "is_financier" };

function NewPayment({ onDone }) {
  const { t, v } = useI18n();
  const user = useUser();
  const { data: lk } = useApi("/lookups");
  const { data: loans } = useApi("/loans");
  const [f, setF] = useState({ kind: "client_receipt", party_id: "", payment_date: today(), currency: "USD",
    amount_original: "", method: "bank transfer", note: "", loan_id: "" });
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  if (!canWrite(user)) return <div className="alert info">{t("readOnly")}</div>;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value, ...(k === "kind" ? { party_id: "", loan_id: "" } : {}) });
  const save = async () => {
    setErr(null); setRes(null);
    try {
      const body = { ...f, party_id: Number(f.party_id), amount_original: Number(f.amount_original),
        loan_id: f.loan_id ? Number(f.loan_id) : null };
      setRes(await api("/payments", { method: "POST", body }));
      onDone();
    } catch (e) { setErr(e.message); }
  };
  const openLoans = (loans || []).filter((l) => l.financier_id === Number(f.party_id) && l.outstanding_usd > 0);
  const docRef = (a) => a.sale_id ? `SALE-${a.sale_id}` : a.purchase_id ? `PUR-${a.purchase_id}` : a.expense_id ? `EXP-${a.expense_id}` : `LOAN-${a.loan_id}`;
  return (
    <div className="card mb">
      <h3>{t("newPayment")}</h3>
      <div className="form">
        <Field label={t("kind")}>
          <select value={f.kind} onChange={set("kind")}>
            {Object.keys(KIND_FILTER).map((k) => <option key={k} value={k}>{v(k)}</option>)}
          </select>
        </Field>
        <Field label={t("party")}>
          <select value={f.party_id} onChange={set("party_id")}>
            <option value="">—</option>
            {lk?.parties.filter((p) => p[KIND_FILTER[f.kind]]).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
        {f.kind === "loan_repayment" && (
          <Field label={t("loans")}>
            <select value={f.loan_id} onChange={set("loan_id")}>
              <option value="">FIFO</option>
              {openLoans.map((l) => <option key={l.loan_id} value={l.loan_id}>#{l.loan_id} · {usd(l.outstanding_usd)}</option>)}
            </select>
          </Field>
        )}
        <Field label={t("date")}><input className="input" type="date" value={f.payment_date} onChange={set("payment_date")} /></Field>
        <Field label={t("currency")}>
          <select value={f.currency} onChange={set("currency")}>{["USD", "TRY", "EUR", "SYP"].map((c) => <option key={c}>{c}</option>)}</select>
        </Field>
        <Field label={t("amount")}><input className="input" type="number" min="0" value={f.amount_original} onChange={set("amount_original")} /></Field>
        <Field label={t("method")}>
          <select value={f.method} onChange={set("method")}>
            {["bank transfer", "cash", "hawala", "cheque", "gold"].map((m) => <option key={m} value={m}>{v(m)}</option>)}
          </select>
        </Field>
        <Field label={t("note")}><input className="input" maxLength={200} value={f.note} onChange={set("note")} /></Field>
        <button className="btn primary" onClick={save}>{t("save")}</button>
      </div>
      <Msg error={err} />
      {res && (
        <div className="alert ok">
          <b>{t("allocationResult")}</b>: PAY-{res.id} · {usd(res.amount_usd, 2)} → {t("allocated")} {usd(res.allocated_usd, 2)}
          {res.unapplied_usd > 0 && <> · {t("unapplied")}: {usd(res.unapplied_usd, 2)}</>}
          <div style={{ marginTop: 6 }}>
            {res.allocations.map((a, i) => <span key={i} className="badge" style={{ marginInlineEnd: 6 }}>{docRef(a)}: {usd(a.amount_usd, 2)}</span>)}
          </div>
        </div>
      )}
    </div>
  );
}

export default function Payments() {
  const { t, v } = useI18n();
  const { data, reload } = useApi("/payments");
  return (
    <Shell title={t("payments")}>
      <NewPayment onDone={reload} />
      <div className="card">
        <DataTable rows={data} tools={<ExportBtn name="payments" />} columns={[
          { key: "payment_id", label: "#" },
          { key: "payment_date", label: t("date") },
          { key: "counterparty", label: t("party"), render: (x, r) => <Link href={`/contacts/${r.party_id}`}>{x}</Link> },
          { key: "direction", label: "↕", type: "badge" },
          { key: "kind", label: t("kind"), render: (x) => v(x) },
          { key: "method", label: t("method"), render: (x) => v(x) },
          { key: "currency", label: t("currency") },
          { key: "amount_original", label: t("amount"), type: "num", digits: 2 },
          { key: "amount_usd", label: t("amountUsd"), type: "usd" },
          { key: "allocated_usd", label: t("allocated"), type: "usd" },
          { key: "unapplied_usd", label: t("unapplied"), type: "usd" },
          { key: "application_status", label: t("status"), type: "badge" },
          { key: "note", label: t("note") },
        ]} />
      </div>
    </Shell>
  );
}
