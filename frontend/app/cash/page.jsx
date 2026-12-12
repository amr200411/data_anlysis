"use client";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { C, SERIES, axis, grid, tooltipStyle } from "@/lib/chart";
import { ArrowDownLeft, ArrowUpRight, Wallet } from "lucide-react";
import Shell from "@/components/Shell";
import { DataTable, ExportBtn, Kpi } from "@/components/ui";
import { useApi } from "@/lib/api";
import { compact, num, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

export default function Cash() {
  const { t, v } = useI18n();
  const { data } = useApi("/cash");
  const series = data ? [...data.movements].reverse().map((m) => ({ d: m.payment_date, b: m.running_balance_usd })) : [];
  return (
    <Shell title={t("cash")}>
      {!data ? <div className="muted">{t("loading")}</div> : (
        <>
          <div className="grid g3 mb">
            <Kpi icon={Wallet} label={t("cashBalance")} value={usd(data.balance_usd)} tone={data.balance_usd < 0 ? "bad" : "good"} />
            <Kpi icon={ArrowDownLeft} tone="good" label={t("inflow")} value={usd(data.total_in_usd)} />
            <Kpi icon={ArrowUpRight} tone="bad" label={t("outflow")} value={usd(data.total_out_usd)} />
          </div>
          <div className="card mb">
            <h3>{t("runningBalance")}</h3>
            <ResponsiveContainer width="100%" height={240}>
              <AreaChart data={series}>
                <CartesianGrid {...grid} />
                <XAxis dataKey="d" {...axis} minTickGap={40} />
                <YAxis tickFormatter={compact} {...axis} />
                <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                <Area dataKey="b" name={t("balance")} stroke={C.primary} fill={C.primarySoft} fillOpacity={0.35} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="grid g2 mb">
            <div className="card">
              <h3>{t("byMethod")}</h3>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={data.by_method.map((m) => ({ ...m, label: v(m.method) }))}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="label" {...axis} />
                  <YAxis tickFormatter={compact} {...axis} />
                  <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                  <Legend iconType="circle" />
                  <Bar dataKey="in_usd" name={t("inflow")} fill={C.good} />
                  <Bar dataKey="out_usd" name={t("outflow")} fill={C.bad} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card">
              <h3>{t("byCurrency")}</h3>
              <DataTable rows={data.by_currency} searchable={false} columns={[
                { key: "currency", label: t("currency") },
                { key: "net_original", label: `${t("net")} (${t("amount")})`, type: "num", digits: 2 },
                { key: "net_usd", label: `${t("net")} (USD)`, type: "usd" },
              ]} />
              <div style={{ height: 12 }} />
              <DataTable rows={data.by_method} searchable={false} columns={[
                { key: "method", label: t("method"), render: (x) => v(x) },
                { key: "in_usd", label: t("inflow"), type: "usd" },
                { key: "out_usd", label: t("outflow"), type: "usd" },
                { key: "net_usd", label: t("net"), type: "usd" },
              ]} />
            </div>
          </div>
          <div className="card">
            <h3>{t("movements")}</h3>
            <DataTable rows={data.movements} tools={<ExportBtn name="payments" />} columns={[
              { key: "payment_date", label: t("date") },
              { key: "counterparty", label: t("party") },
              { key: "direction", label: "↕", type: "badge" },
              { key: "kind", label: t("kind"), render: (x) => v(x) },
              { key: "method", label: t("method"), render: (x) => v(x) },
              { key: "currency", label: t("currency") },
              { key: "signed_original", label: t("amount"), render: (x) => <span className={x < 0 ? "neg" : "pos"}>{num(x, 2)}</span>, type: "num" },
              { key: "signed_usd", label: t("amountUsd"), type: "usd" },
              { key: "running_balance_usd", label: t("runningBalance"), type: "usd" },
            ]} />
          </div>
        </>
      )}
    </Shell>
  );
}
