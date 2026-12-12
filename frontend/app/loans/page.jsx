"use client";
import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, CheckCircle2, Hourglass, Landmark, Plus } from "lucide-react";
import Shell, { canWrite, useUser } from "@/components/Shell";
import { DataTable, ExportBtn, Field, Kpi, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { today, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

function NewLoan({ onDone }) {
  const { t, v } = useI18n();
  const user = useUser();
  const { data: lk } = useApi("/lookups");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ financier_id: "", shipment_id: "", loan_date: today(), due_date: "", principal_usd: "",
    fee_pct: 0, method: "bank transfer", gold_backed: false });
  const [msg, setMsg] = useState({});
  if (!canWrite(user)) return null;
  if (!open) return <button className="btn primary small mb" onClick={() => setOpen(true)}><Plus size={15} aria-hidden />{t("newLoan")}</button>;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const save = async () => {
    try {
      const r = await api("/loans", { method: "POST", body: { ...f, financier_id: Number(f.financier_id),
        shipment_id: f.shipment_id ? Number(f.shipment_id) : null, principal_usd: Number(f.principal_usd), fee_pct: Number(f.fee_pct) } });
      setMsg({ ok: `LOAN-${r.id}: ${t("totalDue")} ${usd(r.total_due_usd, 2)}` });
      onDone();
    } catch (e) { setMsg({ error: e.message }); }
  };
  return (
    <div className="card mb">
      <div className="form">
        <Field label={t("financier")}>
          <select value={f.financier_id} onChange={set("financier_id")}>
            <option value="">—</option>
            {lk?.parties.filter((p) => p.is_financier).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
        <Field label={t("shipment")}>
          <select value={f.shipment_id} onChange={set("shipment_id")}>
            <option value="">—</option>
            {lk?.shipments.map((s) => <option key={s.id} value={s.id}>{s.ref_code}</option>)}
          </select>
        </Field>
        <Field label={t("date")}><input className="input" type="date" value={f.loan_date} onChange={set("loan_date")} /></Field>
        <Field label={t("dueDate")}><input className="input" type="date" value={f.due_date} onChange={set("due_date")} /></Field>
        <Field label={`${t("principal")} (USD)`}><input className="input" type="number" min="0" value={f.principal_usd} onChange={set("principal_usd")} /></Field>
        <Field label={`${t("fee")} %`}><input className="input" type="number" min="0" max="50" step="0.5" value={f.fee_pct} onChange={set("fee_pct")} /></Field>
        <Field label={t("method")}>
          <select value={f.method} onChange={set("method")}>
            {["bank transfer", "cash", "hawala", "gold"].map((m) => <option key={m} value={m}>{v(m)}</option>)}
          </select>
        </Field>
        <label className="check"><input type="checkbox" checked={f.gold_backed} onChange={set("gold_backed")} />{t("gold")}</label>
        <div className="actions">
          <button className="btn primary" onClick={save}>{t("save")}</button>
          <button className="btn" onClick={() => { setOpen(false); setMsg({}); }}>{t("cancel")}</button>
        </div>
      </div>
      <Msg {...msg} />
    </div>
  );
}

export default function Loans() {
  const { t } = useI18n();
  const { data, reload } = useApi("/loans");
  const sum = (k, rows = data || []) => rows.reduce((s, r) => s + r[k], 0);
  const late = (data || []).filter((l) => l.days_past_due > 0);
  return (
    <Shell title={t("loans")}>
      {data && (
        <div className="grid g4 mb">
          <Kpi icon={Landmark} label={t("principal")} value={usd(sum("principal_usd"))} sub={`${t("fee")}: ${usd(sum("fee_usd"))}`} />
          <Kpi icon={CheckCircle2} label={t("repaid")} value={usd(sum("repaid_usd"))} tone="good" />
          <Kpi icon={Hourglass} label={t("outstanding")} value={usd(sum("outstanding_usd"))} tone="warn" />
          <Kpi icon={AlertTriangle} label={t("loansPastDue")} value={late.length} tone="bad" sub={usd(sum("outstanding_usd", late))} />
        </div>
      )}
      <NewLoan onDone={reload} />
      <div className="card">
        <DataTable rows={data} tools={<ExportBtn name="loans" />} columns={[
          { key: "loan_id", label: "#" },
          { key: "financier", label: t("financier"), render: (x, r) => <Link href={`/contacts/${r.financier_id}`}>{x}</Link> },
          { key: "shipment_ref", label: t("shipment"), render: (x, r) => x && <Link href={`/shipments/${r.shipment_id}`}>{x}</Link> },
          { key: "loan_date", label: t("date") },
          { key: "due_date", label: t("dueDate") },
          { key: "principal_usd", label: t("principal"), type: "usd" },
          { key: "fee_pct", label: `${t("fee")} %`, type: "num", digits: 2 },
          { key: "total_due_usd", label: t("totalDue"), type: "usd" },
          { key: "repaid_usd", label: t("repaid"), type: "usd" },
          { key: "outstanding_usd", label: t("outstanding"), type: "usd" },
          { key: "days_past_due", label: t("pastDue"), type: "num" },
          { key: "gold_backed", label: t("gold"), type: "bool" },
          { key: "status", label: t("status"), type: "badge" },
        ]} />
      </div>
    </Shell>
  );
}
