"use client";
import { useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { C, SERIES, axis, grid, tooltipStyle } from "@/lib/chart";
import Shell from "@/components/Shell";
import { DataTable, Note, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { compact, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

export default function AI() {
  const { t, v, lang } = useI18n();
  const { data: summary } = useApi(`/ai/summary?lang=${lang}`);
  const { data: alerts } = useApi("/ai/alerts");
  const { data: anomalies } = useApi("/ai/anomalies");
  const { data: fc } = useApi("/ai/forecast");
  const [sev, setSev] = useState("all");

  const chart = fc ? [
    ...fc.history.map((h) => ({ m: h.year_month, in: h.in_usd, out: h.out_usd, net: h.net_usd })),
    ...fc.forecast.map((f) => ({ m: `${f.year_month}*`, fin: f.projected_in_usd, fout: f.projected_out_usd, net: f.projected_net_usd })),
  ] : [];

  return (
    <Shell title={t("ai")}>
      <Note>{t("aiNote")}</Note>

      <div className="grid g2 mb">
        <div className="card summary">
          <h3>{t("summary")}</h3>
          {summary ? summary.paragraphs.map((p, i) => <p key={i}>{p}</p>) : <div className="muted">{t("loading")}</div>}
        </div>
        <div className="card">
          <h3>{t("actions")}</h3>
          <ol className="steps-list">
            {summary?.actions.map((a, i) => <li key={i}>{a}</li>)}
          </ol>
          <h3 style={{ marginTop: 18 }}>{t("forecast")} <small>{t("forecastMethod")}</small></h3>
          <DataTable rows={fc?.forecast} searchable={false} columns={[
            { key: "year_month", label: "" },
            { key: "projected_in_usd", label: t("projectedIn"), type: "usd" },
            { key: "projected_out_usd", label: t("projectedOut"), type: "usd" },
            { key: "loans_due_usd", label: t("loansDue"), type: "usd" },
            { key: "receivables_due_usd", label: t("receivablesDue"), type: "usd" },
            { key: "projected_balance_usd", label: t("projectedBalance"), type: "usd" },
          ]} />
        </div>
      </div>

      <div className="card mb">
        <h3>{t("forecast")} <small>* = {t("forecast")}</small></h3>
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart data={chart}>
            <CartesianGrid {...grid} />
            <XAxis dataKey="m" {...axis} />
            <YAxis tickFormatter={compact} {...axis} />
            <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
            <Legend iconType="circle" />
            <Bar dataKey="in" name={t("inflow")} fill={C.good} />
            <Bar dataKey="out" name={t("outflow")} fill={C.bad} />
            <Bar dataKey="fin" name={t("projectedIn")} fill={C.goodSoft} />
            <Bar dataKey="fout" name={t("projectedOut")} fill={C.badSoft} />
            <Line dataKey="net" name={t("net")} stroke={C.ink} strokeWidth={2} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="card mb">
        <h3>{t("anomalies")} <small>{anomalies?.length}</small></h3>
        <div className="tabs" role="tablist">
          {["all", "high", "medium"].map((s) => <button key={s} role="tab" aria-selected={sev === s} onClick={() => setSev(s)}>{t(s)}</button>)}
        </div>
        <DataTable rows={anomalies?.filter((a) => sev === "all" || a.severity === sev)} columns={[
          { key: "severity", label: t("severity"), type: "badge" },
          { key: "type", label: t("type"), render: (x) => v(x) },
          { key: "reference", label: t("reference") },
          { key: "party", label: t("party") },
          { key: "amount_usd", label: t("amountUsd"), type: "usd" },
          { key: "score", label: t("score"), type: "num", digits: 1 },
          { key: "reason", label: t("reason") },
        ]} />
      </div>

      <div className="card">
        <h3>{t("alerts")} <small>{alerts?.length}</small></h3>
        <DataTable rows={alerts} columns={[
          { key: "severity", label: t("severity"), type: "badge" },
          { key: "kind", label: t("type"), render: (x) => v(x) },
          { key: "title", label: t("reference") },
          { key: "amount_usd", label: t("amountUsd"), type: "usd" },
          { key: "days", label: t("days"), type: "num" },
        ]} />
      </div>
    </Shell>
  );
}
