"use client";
import Link from "next/link";
import { use, useState } from "react";
import { Anchor, Clock, Container, Factory, FileCheck2, MapPinned, Package, PackageCheck, Receipt, Scale, Ship, TrendingUp, Truck, Weight } from "lucide-react";
import Shell, { canWrite, useUser } from "@/components/Shell";
import { Badge, DataTable, Field, Kpi, Msg } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { pct, today, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

const STAGES = ["at_origin", "at_sea", "at_mersin", "customs_clearance", "crossing", "delivered"];
const STAGE_ICONS = { at_origin: Factory, at_sea: Ship, at_mersin: Anchor, customs_clearance: FileCheck2, crossing: MapPinned, delivered: PackageCheck };

function Actions({ id, stage, onDone }) {
  const { t, v } = useI18n();
  const user = useUser();
  const { data: lk } = useApi("/lookups");
  const next = STAGES.filter((s) => STAGES.indexOf(s) > STAGES.indexOf(stage));
  const [st, setSt] = useState({ stage: next[0], event_date: today(), note: "" });
  const [ex, setEx] = useState({ payee_id: "", stage: "at_mersin", category: "", expense_date: today(), currency: "USD", amount_original: "" });
  const [msg, setMsg] = useState({});
  if (!canWrite(user)) return null;
  const run = async (fn) => {
    try { await fn(); setMsg({ ok: t("saved") }); onDone(); } catch (e) { setMsg({ error: e.message }); }
  };
  return (
    <div className="grid g2 mb">
      {next.length > 0 && (
        <div className="card">
          <h3>{t("advanceStage")}</h3>
          <div className="form">
            <Field label={t("stage")}>
              <select value={st.stage} onChange={(e) => setSt({ ...st, stage: e.target.value })}>
                {next.map((s) => <option key={s} value={s}>{v(s)}</option>)}
              </select>
            </Field>
            <Field label={t("date")}><input className="input" type="date" value={st.event_date} onChange={(e) => setSt({ ...st, event_date: e.target.value })} /></Field>
            <Field label={t("note")}><input className="input" maxLength={200} value={st.note} onChange={(e) => setSt({ ...st, note: e.target.value })} /></Field>
            <button className="btn primary" onClick={() => run(() => api(`/shipments/${id}/stage`, { method: "POST", body: st }))}>{t("save")}</button>
          </div>
        </div>
      )}
      <div className="card">
        <h3>{t("addExpense")}</h3>
        <div className="form">
          <Field label={t("vendor")}>
            <select value={ex.payee_id} onChange={(e) => setEx({ ...ex, payee_id: e.target.value })}>
              <option value="">—</option>
              {lk?.parties.filter((p) => p.is_vendor).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Field>
          <Field label={t("stage")}>
            <select value={ex.stage} onChange={(e) => setEx({ ...ex, stage: e.target.value })}>
              {STAGES.map((s) => <option key={s} value={s}>{v(s)}</option>)}
            </select>
          </Field>
          <Field label={t("category")}><input className="input" value={ex.category} onChange={(e) => setEx({ ...ex, category: e.target.value })} /></Field>
          <Field label={t("date")}><input className="input" type="date" value={ex.expense_date} onChange={(e) => setEx({ ...ex, expense_date: e.target.value })} /></Field>
          <Field label={t("currency")}>
            <select value={ex.currency} onChange={(e) => setEx({ ...ex, currency: e.target.value })}>
              {["USD", "TRY", "EUR", "SYP"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </Field>
          <Field label={t("amount")}><input className="input" type="number" min="0" value={ex.amount_original} onChange={(e) => setEx({ ...ex, amount_original: e.target.value })} /></Field>
          <button className="btn primary" onClick={() => run(() => api(`/shipments/${id}/expenses`, {
            method: "POST", body: { ...ex, payee_id: Number(ex.payee_id), amount_original: Number(ex.amount_original) } }))}>{t("save")}</button>
        </div>
      </div>
      <div style={{ gridColumn: "1 / -1" }}><Msg {...msg} /></div>
    </div>
  );
}

export default function ShipmentDetail({ params }) {
  const { id } = use(params);
  const { t, v } = useI18n();
  const { data, reload } = useApi(`/shipments/${encodeURIComponent(id)}`);
  const p = data?.pnl;
  const reached = new Set(data?.events.map((e) => e.stage));
  return (
    <Shell title={p ? `${p.shipment_ref} · ${p.origin_country} → ${p.port_of_entry} → ${p.border_crossing} → ${p.destination_city}` : t("shipments")}>
      {!p ? <div className="muted">{t("loading")}</div> : (
        <>
          <div className="card mb">
            <h3>{t("stages")} <Badge value={p.current_stage} /></h3>
            <div className="timeline">
              {STAGES.map((s) => {
                const ev = data.events.find((e) => e.stage === s);
                return (
                  <div key={s} className={`step ${reached.has(s) ? "done" : ""} ${s === p.current_stage ? "current" : ""}`}
                    aria-current={s === p.current_stage ? "step" : undefined}>
                    <div className="dot">{(() => { const I = STAGE_ICONS[s]; return <I size={14} aria-hidden />; })()}</div>
                    <div>{v(s)}</div>
                    <div className="date">{ev?.event_date || "—"}</div>
                  </div>
                );
              })}
            </div>
            <div className="meta">
              <span><Package size={14} aria-hidden />{t("goods")}: <b>{p.goods_description}</b></span>
              <span><Container size={14} aria-hidden />{t("containers")}: <b>{p.containers}</b></span>
              <span><Weight size={14} aria-hidden />{t("weight")}: <b>{p.weight_kg?.toLocaleString("en-US")}</b></span>
              <span><Truck size={14} aria-hidden />{t("carrier")}: <b>{p.carrier}</b></span>
            </div>
          </div>
          <div className="grid g4 mb">
            <Kpi icon={TrendingUp} label={t("revenue")} value={usd(p.revenue_usd)} />
            <Kpi icon={Receipt} label={t("directCost")} value={usd(p.direct_cost_usd)} sub={`${t("financingFee")}: ${usd(p.financing_fee_usd)}`} />
            <Kpi icon={Scale} label={t("margin")} value={usd(p.gross_margin_usd)} tone={p.gross_margin_usd < 0 ? "bad" : "good"} sub={pct(p.margin_pct)} />
            <Kpi icon={Clock} label={t("cashGap")} value={`${p.cash_gap_days} ${t("days")}`}
              sub={`${t("openReceivables")}: ${usd(p.open_balance_usd)}`} tone={p.cash_gap_days > 120 ? "warn" : ""} />
          </div>
          <Actions id={id} stage={p.current_stage} onDone={reload} />
          <div className="card mb">
            <h3>{t("invoices")}</h3>
            <DataTable rows={data.invoices} searchable={false} columns={[
              { key: "invoice_ref", label: t("reference") },
              { key: "client", label: t("client"), render: (x, r) => <Link href={`/contacts/${r.client_id}`}>{x}</Link> },
              { key: "invoice_date", label: t("date") },
              { key: "currency", label: t("currency") },
              { key: "amount_usd", label: t("amountUsd"), type: "usd" },
              { key: "amount_paid_usd", label: t("paid"), type: "usd" },
              { key: "balance_usd", label: t("balance"), type: "usd" },
              { key: "settlement_status", label: t("status"), type: "badge" },
            ]} />
          </div>
          <div className="card mb">
            <h3>{t("directCost")}</h3>
            <DataTable rows={data.bills} columns={[
              { key: "ref", label: t("reference") },
              { key: "doc_date", label: t("date") },
              { key: "party", label: t("vendor"), render: (x, r) => <Link href={`/contacts/${r.party_id}`}>{x}</Link> },
              { key: "stage", label: t("stage"), render: (x) => v(x) },
              { key: "category", label: t("category") },
              { key: "currency", label: t("currency") },
              { key: "amount_original", label: t("amount"), type: "num", digits: 2 },
              { key: "amount_usd", label: t("amountUsd"), type: "usd" },
              { key: "balance_usd", label: t("balance"), type: "usd" },
            ]} />
          </div>
          {data.loans.length > 0 && (
            <div className="card">
              <h3>{t("loans")}</h3>
              <DataTable rows={data.loans} searchable={false} columns={[
                { key: "loan_id", label: "#" },
                { key: "financier", label: t("financier") },
                { key: "principal_usd", label: t("principal"), type: "usd" },
                { key: "fee_usd", label: t("fee"), type: "usd" },
                { key: "outstanding_usd", label: t("outstanding"), type: "usd" },
                { key: "status", label: t("status"), type: "badge" },
              ]} />
            </div>
          )}
        </>
      )}
    </Shell>
  );
}
