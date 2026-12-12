"use client";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertTriangle, ArrowRight, Banknote, Clock, FileText, Gauge, Landmark, Ship, TrendingUp, Wallet } from "lucide-react";
import Shell from "@/components/Shell";
import { DataTable, Kpi, KpiSkeleton } from "@/components/ui";
import { useApi } from "@/lib/api";
import { C, axis, grid, tooltipStyle, useMotion } from "@/lib/chart";
import { compact, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

export default function Dashboard() {
  const { t, v } = useI18n();
  const anim = useMotion();
  const { data: k } = useApi("/reports/kpis");
  const { data: monthly } = useApi("/reports/monthly");
  const { data: ageing } = useApi("/reports/ageing");
  const { data: alerts } = useApi("/ai/alerts");
  const { data: top } = useApi("/reports/top-clients");

  return (
    <Shell title={t("dashboard")}>
      {!k ? <><KpiSkeleton /><KpiSkeleton /></> : (
        <>
          <div className="grid g4 mb">
            <Kpi icon={FileText} label={t("totalInvoiced")} value={usd(k.total_invoiced_usd)} sub={`${t("collected")}: ${usd(k.collected_usd)}`} />
            <Kpi icon={Banknote} label={t("openReceivables")} value={usd(k.open_receivables_usd)} tone="warn"
              sub={`${t("chaseReceivables")}: ${usd(k.chase_receivables_usd)}`} />
            <Kpi icon={TrendingUp} label={t("grossMargin")} value={usd(k.gross_margin_usd)} tone="good" sub={`${t("marginPct")}: ${k.margin_pct}%`} />
            <Kpi icon={Wallet} label={t("cashBalance")} value={usd(k.cash_balance_usd)} sub={`${t("payables")}: ${usd(k.payables_usd)}`} />
            <Kpi icon={Landmark} label={t("loansOutstanding")} value={usd(k.loans_outstanding_usd)} tone="bad"
              sub={`${t("loansPastDue")}: ${k.loans_past_due}`} />
            <Kpi icon={Clock} label={t("avgCashGap")} value={`${Math.round(k.avg_cash_gap_days)} ${t("days")}`}
              sub={`${t("worstCashGap")}: ${k.worst_cash_gap_days} ${t("days")}`} />
            <Kpi icon={Ship} label={t("shipments")} value={k.shipments_total}
              sub={`${t("inTransit")}: ${k.shipments_in_transit} · ${t("lossShipments")}: ${k.loss_making_shipments}`} />
            <Kpi icon={Gauge} label={t("overLimit")} value={usd(k.over_credit_limit_usd)} tone="bad"
              sub={`${t("unapplied")}: ${usd(k.unapplied_client_money_usd)}`} />
          </div>

          <div className="grid g2 mb">
            <div className="card">
              <h3>{t("monthlyFlow")}</h3>
              <ResponsiveContainer width="100%" height={280}>
                <ComposedChart data={monthly || []}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="year_month" {...axis} />
                  <YAxis tickFormatter={compact} {...axis} />
                  <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                  <Legend iconType="circle" />
                  <Bar dataKey="revenue_usd" name={t("revenue")} fill={C.primary} radius={[4, 4, 0, 0]} isAnimationActive={anim} />
                  <Bar dataKey="cost_usd" name={t("cost")} fill={C.slate} radius={[4, 4, 0, 0]} isAnimationActive={anim} />
                  <Line dataKey="margin_usd" name={t("margin")} stroke={C.good} strokeWidth={2.5} dot={false} isAnimationActive={anim} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <div className="card">
              <h3>{t("cashFlow")}</h3>
              <ResponsiveContainer width="100%" height={280}>
                <ComposedChart data={monthly || []}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="year_month" {...axis} />
                  <YAxis tickFormatter={compact} {...axis} />
                  <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                  <Legend iconType="circle" />
                  <Bar dataKey="in_usd" name={t("inflow")} fill={C.good} radius={[4, 4, 0, 0]} isAnimationActive={anim} />
                  <Bar dataKey="out_usd" name={t("outflow")} fill={C.bad} radius={[4, 4, 0, 0]} isAnimationActive={anim} />
                  <Line dataKey="net_usd" name={t("net")} stroke={C.ink} strokeWidth={2} isAnimationActive={anim} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid g2 mb">
            <div className="card">
              <h3>{t("ageing")}</h3>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={(ageing?.buckets || []).map((b) => ({ ...b, label: v(b.bucket) }))}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="label" {...axis} />
                  <YAxis tickFormatter={compact} {...axis} />
                  <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                  <Bar dataKey="balance_usd" name={t("balance")} fill={C.accent} radius={[4, 4, 0, 0]} isAnimationActive={anim} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card">
              <h3>
                <span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}><AlertTriangle size={17} color={C.warn} aria-hidden />{t("alerts")}</span>
                <Link href="/ai" className="btn small">{t("ai")}<ArrowRight size={14} className="flip" aria-hidden /></Link>
              </h3>
              <DataTable rows={(alerts || []).slice(0, 7)} searchable={false} pageSize={7} columns={[
                { key: "severity", label: t("severity"), type: "badge" },
                { key: "kind", label: t("type"), render: (x) => v(x) },
                { key: "title", label: t("reference") },
                { key: "amount_usd", label: t("amount"), type: "usd" },
                { key: "days", label: t("days"), type: "num" },
              ]} />
            </div>
          </div>

          <div className="card">
            <h3>{t("topClients")}</h3>
            <DataTable rows={top} searchable={false} columns={[
              { key: "counterparty", label: t("name"), render: (x, r) => <Link href={`/contacts/${r.party_id}`}>{x}</Link> },
              { key: "city", label: t("city") },
              { key: "collection_policy", label: t("policy"), type: "badge" },
              { key: "total_invoiced_usd", label: t("invoiced"), type: "usd" },
              { key: "total_received_usd", label: t("received"), type: "usd" },
              { key: "balance_usd", label: t("balance"), type: "usd" },
              { key: "over_credit_limit_usd", label: t("overLimit"), type: "usd" },
            ]} />
          </div>
        </>
      )}
    </Shell>
  );
}
