"use client";
import Link from "next/link";
import { useState } from "react";
import { Plus } from "lucide-react";
import Shell, { canWrite, useUser } from "@/components/Shell";
import { DataTable, ExportBtn, Field, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { today, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

function NewShipment({ onDone, count }) {
  const { t } = useI18n();
  const user = useUser();
  const [open, setOpen] = useState(false);
  const blank = () => ({ ref_code: `MER-26-${String(count + 1).padStart(3, "0")}`, origin_country: "", border_crossing: "Bab al-Hawa",
    destination_city: "", carrier: "", containers: 1, weight_kg: 0, goods_description: "", etd_origin: today() });
  const [f, setF] = useState(blank);
  const [err, setErr] = useState(null);
  if (!canWrite(user)) return null;
  if (!open) return <button className="btn primary small" onClick={() => { setF(blank()); setOpen(true); }}><Plus size={15} aria-hidden />{t("new")}</button>;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    try {
      await api("/shipments", { method: "POST", body: { ...f, containers: Number(f.containers), weight_kg: Number(f.weight_kg) } });
      setOpen(false); onDone();
    } catch (e) { setErr(e.message); }
  };
  return (
    <div className="card mb">
      <div className="form">
        <Field label={t("reference")}><input className="input" value={f.ref_code} onChange={set("ref_code")} /></Field>
        <Field label={t("origin")}><input className="input" value={f.origin_country} onChange={set("origin_country")} /></Field>
        <Field label={t("border")}><input className="input" value={f.border_crossing} onChange={set("border_crossing")} /></Field>
        <Field label={t("destination")}><input className="input" value={f.destination_city} onChange={set("destination_city")} /></Field>
        <Field label={t("carrier")}><input className="input" value={f.carrier} onChange={set("carrier")} /></Field>
        <Field label={t("containers")}><input className="input" type="number" min="1" value={f.containers} onChange={set("containers")} /></Field>
        <Field label={t("weight")}><input className="input" type="number" min="0" value={f.weight_kg} onChange={set("weight_kg")} /></Field>
        <Field label={t("goods")}><input className="input" value={f.goods_description} onChange={set("goods_description")} /></Field>
        <Field label={t("date")}><input className="input" type="date" value={f.etd_origin} onChange={set("etd_origin")} /></Field>
        <div className="actions">
          <button className="btn primary" onClick={save}>{t("save")}</button>
          <button className="btn" onClick={() => setOpen(false)}>{t("cancel")}</button>
        </div>
      </div>
      <Msg error={err} />
    </div>
  );
}

export default function Shipments() {
  const { t } = useI18n();
  const { data, reload } = useApi("/shipments");
  return (
    <Shell title={t("shipments")}>
      <NewShipment onDone={reload} count={data?.length || 0} />
      <div className="card">
        <DataTable rows={data} tools={<ExportBtn name="shipments" />} columns={[
          { key: "shipment_ref", label: t("reference"), render: (x, r) => <Link href={`/shipments/${r.shipment_id}`}>{x}</Link> },
          { key: "origin_country", label: t("origin") },
          { key: "destination_city", label: t("destination") },
          { key: "goods_description", label: t("goods") },
          { key: "containers", label: t("containers"), type: "num" },
          { key: "current_stage", label: t("stage"), type: "badge" },
          { key: "revenue_usd", label: t("revenue"), type: "usd" },
          { key: "direct_cost_usd", label: t("directCost"), type: "usd" },
          { key: "gross_margin_usd", label: t("margin"), type: "usd" },
          { key: "margin_pct", label: t("marginPct"), type: "pct" },
          { key: "open_balance_usd", label: t("openReceivables"), type: "usd" },
          { key: "cash_gap_days", label: t("cashGap"), type: "num" },
        ]} footer={(rows) => (
          <tr>
            <td colSpan={6}><b>{t("total")}</b></td>
            {["revenue_usd", "direct_cost_usd", "gross_margin_usd"].map((k) => (
              <td key={k} className="num"><b>{usd(rows.reduce((s, r) => s + r[k], 0))}</b></td>
            ))}
            <td /><td className="num"><b>{usd(rows.reduce((s, r) => s + r.open_balance_usd, 0))}</b></td><td />
          </tr>
        )} />
      </div>
    </Shell>
  );
}
