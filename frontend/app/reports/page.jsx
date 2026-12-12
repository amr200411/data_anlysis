"use client";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { C, SERIES, axis, grid, tooltipStyle } from "@/lib/chart";
import Shell from "@/components/Shell";
import { DataTable, ExportBtn } from "@/components/ui";
import { useApi } from "@/lib/api";
import { compact, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

const COLORS = SERIES;

export default function Reports() {
  const { t, v } = useI18n();
  const [tab, setTab] = useState("city");
  const { data: city } = useApi("/reports/margin-by-city");
  const { data: stage } = useApi("/reports/cost-by-stage");
  const { data: vendors } = useApi("/reports/vendors");
  const { data: cur } = useApi("/reports/currency");
  const { data: fin } = useApi("/reports/financing");
  const { data: beh } = useApi("/reports/payment-behaviour");
  const { data: checks } = useApi("/reports/checks");

  const curByCcy = Object.values((cur || []).reduce((acc, r) => {
    acc[r.currency] = acc[r.currency] || { currency: r.currency, amount_usd: 0 };
    acc[r.currency].amount_usd += r.amount_usd;
    return acc;
  }, {}));

  const tabs = [["city", t("marginByCity")], ["stage", t("costByStage")], ["vendors", t("vendors")],
    ["currency", t("currencyExposure")], ["financing", t("financing")], ["behaviour", t("paymentBehaviour")], ["checks", t("checks")]];

  return (
    <Shell title={t("reports")}>
      <div className="tabs" role="tablist">
        {tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{l}</button>)}
      </div>

      {tab === "city" && (
        <div className="card">
          <h3>{t("marginByCity")}</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={city || []}>
              <CartesianGrid {...grid} />
              <XAxis dataKey="destination_city" {...axis} />
              <YAxis tickFormatter={compact} {...axis} />
              <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
              <Legend iconType="circle" />
              <Bar dataKey="revenue_usd" name={t("revenue")} fill={C.primary} radius={[4, 4, 0, 0]} />
              <Bar dataKey="margin_usd" name={t("margin")} fill={C.good} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <DataTable rows={city} searchable={false} columns={[
            { key: "destination_city", label: t("destination") },
            { key: "shipments", label: t("shipments"), type: "num" },
            { key: "revenue_usd", label: t("revenue"), type: "usd" },
            { key: "margin_usd", label: t("margin"), type: "usd" },
            { key: "margin_pct", label: t("marginPct"), render: (x) => `${x.toFixed(1)}%` },
          ]} />
        </div>
      )}

      {tab === "stage" && stage && (
        <div className="grid g2">
          <div className="card">
            <h3>{t("costByStage")}</h3>
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie data={stage.by_stage.map((s) => ({ ...s, name: v(s.stage) }))} dataKey="amount_usd" nameKey="name" outerRadius={110} label={(e) => e.name}>
                  {stage.by_stage.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <h3>{t("category")}</h3>
            <DataTable rows={stage.by_category} searchable={false} pageSize={14} columns={[
              { key: "stage", label: t("stage"), render: (x) => v(x) },
              { key: "category", label: t("category") },
              { key: "amount_usd", label: t("amountUsd"), type: "usd" },
            ]} />
          </div>
        </div>
      )}

      {tab === "vendors" && (
        <div className="card">
          <h3>{t("vendors")} <ExportBtn name="bills" /></h3>
          <DataTable rows={vendors} searchable={false} columns={[
            { key: "party", label: t("vendor") },
            { key: "shipments", label: t("shipments"), type: "num" },
            { key: "documents", label: "#", type: "num" },
            { key: "total_billed_usd", label: t("total"), type: "usd" },
            { key: "avg_per_shipment_usd", label: `Ø / ${t("shipment")}`, type: "usd" },
            { key: "paid_usd", label: t("paid"), type: "usd" },
            { key: "open_usd", label: t("balance"), type: "usd" },
            { key: "loss_shipments", label: t("lossShipments"), type: "num" },
          ]} />
        </div>
      )}

      {tab === "currency" && (
        <div className="grid g2">
          <div className="card">
            <h3>{t("currencyExposure")}</h3>
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie data={curByCcy} dataKey="amount_usd" nameKey="currency" outerRadius={105} label={(e) => e.currency}>
                  {curByCcy.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <DataTable rows={cur} searchable={false} columns={[
              { key: "currency", label: t("currency") },
              { key: "settlement_status", label: t("status"), type: "badge" },
              { key: "amount_usd", label: t("amountUsd"), type: "usd" },
            ]} />
          </div>
        </div>
      )}

      {tab === "financing" && fin && (
        <div className="grid g2">
          <div className="card">
            <h3>{t("financing")}</h3>
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={fin.per_month}>
                <CartesianGrid {...grid} />
                <XAxis dataKey="year_month" {...axis} />
                <YAxis tickFormatter={compact} {...axis} />
                <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                <Legend iconType="circle" />
                <Bar dataKey="principal_usd" name={t("principal")} fill={C.violet} radius={[4, 4, 0, 0]} />
                <Bar dataKey="fee_usd" name={t("fee")} fill={C.warn} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <h3>{t("financier")}</h3>
            <DataTable rows={fin.per_financier} searchable={false} columns={[
              { key: "financier", label: t("financier") },
              { key: "status", label: t("status"), type: "badge" },
              { key: "outstanding_usd", label: t("outstanding"), type: "usd" },
            ]} />
          </div>
        </div>
      )}

      {tab === "behaviour" && (
        <div className="card">
          <h3>{t("paymentBehaviour")}</h3>
          <DataTable rows={beh} searchable={false} columns={[
            { key: "counterparty", label: t("client") },
            ...["bank transfer", "cash", "hawala", "cheque"].map((m) => ({ key: m, label: v(m), type: "usd" })),
            { key: "total", label: t("total"), type: "usd" },
          ]} />
        </div>
      )}

      {tab === "checks" && (
        <div className="card">
          <h3>{t("checks")}</h3>
          <DataTable rows={checks} searchable={false} columns={[
            { key: "check", label: t("checks") },
            { key: "value", label: t("result"), type: "num", digits: 2 },
            { key: "expected", label: "=", type: "num" },
            { key: "ok", label: "✓", render: (x) => <span className={`badge ${x ? "good" : "bad"}`}>{x ? "OK" : "FAIL"}</span> },
          ]} />
        </div>
      )}
    </Shell>
  );
}
