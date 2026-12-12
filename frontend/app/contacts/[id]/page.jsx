"use client";
import Link from "next/link";
import { use } from "react";
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { C, SERIES, axis, grid, tooltipStyle } from "@/lib/chart";
import { ArrowDownLeft, ArrowUpRight, Gauge, MapPin, Phone, Scale } from "lucide-react";
import Shell from "@/components/Shell";
import { Badge, DataTable, Kpi } from "@/components/ui";
import { useApi } from "@/lib/api";
import { compact, usd } from "@/lib/format";
import { useI18n } from "@/lib/i18n";

export default function ContactDetail({ params }) {
  const { id } = use(params);
  const { t, v } = useI18n();
  const { data } = useApi(`/contacts/${encodeURIComponent(id)}`);
  const a = data?.account;
  return (
    <Shell title={a ? a.counterparty : t("contacts")}>
      {!a ? <div className="muted">{t("loading")}</div> : (
        <>
          <div className="meta mb" style={{ marginTop: 0 }}>
            <Badge value={a.type} /><Badge value={a.collection_policy} />
            <span><MapPin size={14} aria-hidden /><b>{a.country} / {a.city}</b></span>
            <span dir="ltr"><Phone size={14} aria-hidden /><b>{a.phone}</b></span>
          </div>
          <div className="grid g4 mb">
            <Kpi icon={Scale} label={t("balance")} value={usd(a.balance_usd)} tone={a.balance_usd > 0 ? "warn" : "good"} sub={v(a.position)} />
            <Kpi icon={ArrowUpRight} label={t("debit")} value={usd(a.total_debit_usd)} />
            <Kpi icon={ArrowDownLeft} label={t("credit")} value={usd(a.total_credit_usd)} />
            <Kpi icon={Gauge} label={t("creditLimit")} value={usd(a.credit_limit_usd)}
              tone={a.over_credit_limit_usd > 0 ? "bad" : ""} sub={`${t("overLimit")}: ${usd(a.over_credit_limit_usd)}`} />
          </div>
          <div className="card mb">
            <h3>{t("ledger")}</h3>
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={data.ledger}>
                <CartesianGrid {...grid} />
                <XAxis dataKey="entry_date" {...axis} />
                <YAxis tickFormatter={compact} {...axis} />
                <Tooltip formatter={(x) => usd(x)} {...tooltipStyle} />
                <Line type="stepAfter" dataKey="running_balance_usd" name={t("runningBalance")} stroke={C.primary} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
            <DataTable rows={data.ledger} pageSize={20} columns={[
              { key: "entry_date", label: t("date") },
              { key: "entry_type", label: t("entry"), render: (x) => v(x) },
              { key: "reference", label: t("reference") },
              { key: "shipment_ref", label: t("shipment") },
              { key: "debit_usd", label: t("debit"), type: "usd" },
              { key: "credit_usd", label: t("credit"), type: "usd" },
              { key: "running_balance_usd", label: t("runningBalance"), type: "usd" },
            ]} />
          </div>
          {data.invoices.length > 0 && (
            <div className="card mb">
              <h3>{t("invoices")}</h3>
              <DataTable rows={data.invoices} columns={[
                { key: "invoice_ref", label: t("reference") },
                { key: "invoice_date", label: t("date") },
                { key: "shipment_ref", label: t("shipment"), render: (x, r) => <Link href={`/shipments/${r.shipment_id}`}>{x}</Link> },
                { key: "currency", label: t("currency") },
                { key: "amount_usd", label: t("amountUsd"), type: "usd" },
                { key: "amount_paid_usd", label: t("paid"), type: "usd" },
                { key: "balance_usd", label: t("balance"), type: "usd" },
                { key: "due_date", label: t("dueDate") },
                { key: "settlement_status", label: t("status"), type: "badge" },
                { key: "ageing_bucket", label: t("bucket"), type: "badge" },
              ]} />
            </div>
          )}
          {data.bills.length > 0 && (
            <div className="card mb">
              <h3>{t("vendor")}</h3>
              <DataTable rows={data.bills} columns={[
                { key: "ref", label: t("reference") },
                { key: "doc_date", label: t("date") },
                { key: "shipment_ref", label: t("shipment") },
                { key: "category", label: t("category") },
                { key: "currency", label: t("currency") },
                { key: "amount_usd", label: t("amountUsd"), type: "usd" },
                { key: "paid_usd", label: t("paid"), type: "usd" },
                { key: "balance_usd", label: t("balance"), type: "usd" },
              ]} />
            </div>
          )}
          {data.loans.length > 0 && (
            <div className="card mb">
              <h3>{t("loans")}</h3>
              <DataTable rows={data.loans} searchable={false} columns={[
                { key: "loan_id", label: "#" },
                { key: "loan_date", label: t("date") },
                { key: "principal_usd", label: t("principal"), type: "usd" },
                { key: "total_due_usd", label: t("totalDue"), type: "usd" },
                { key: "repaid_usd", label: t("repaid"), type: "usd" },
                { key: "outstanding_usd", label: t("outstanding"), type: "usd" },
                { key: "status", label: t("status"), type: "badge" },
              ]} />
            </div>
          )}
          <div className="card">
            <h3>{t("payments")}</h3>
            <DataTable rows={data.payments} columns={[
              { key: "payment_id", label: "#" },
              { key: "payment_date", label: t("date") },
              { key: "kind", label: t("kind"), render: (x) => v(x) },
              { key: "method", label: t("method"), render: (x) => v(x) },
              { key: "currency", label: t("currency") },
              { key: "amount_original", label: t("amount"), type: "num", digits: 2 },
              { key: "amount_usd", label: t("amountUsd"), type: "usd" },
              { key: "allocated_usd", label: t("allocated"), type: "usd" },
              { key: "application_status", label: t("status"), type: "badge" },
            ]} />
          </div>
        </>
      )}
    </Shell>
  );
}
