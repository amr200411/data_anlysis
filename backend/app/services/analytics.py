"""Raporlar ve gösterge paneli: Excel'deki PIVOT_GUIDE sorularının tamamını ve CHECKS
kontrollerini doğrudan veritabanından üretir."""
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from . import finance as f


def r2(v) -> float:
    return round(float(v), 2)


def kpis(db: Session) -> dict:
    inv, pnl, ln, pay, acc = f.invoices(db), f.shipment_pnl(db), f.loans(db), f.payments(db), f.account_summary(db)
    clients = acc[acc.type == "client"]
    cash = f.cash_box(db)
    return {
        "as_of": str(f.as_of().date()),
        "total_invoiced_usd": r2(inv.amount_usd.sum()),
        "collected_usd": r2(inv.amount_paid_usd.sum()),
        "open_receivables_usd": r2(inv.balance_usd.sum()),
        "chase_receivables_usd": r2(inv[~inv.excluded_from_chasing].balance_usd.sum()),
        "no_chase_receivables_usd": r2(inv[inv.excluded_from_chasing].balance_usd.sum()),
        "overdue_receivables_usd": r2(inv[inv.days_overdue > 0].balance_usd.sum()),
        "clients_in_credit_usd": r2(-clients[clients.balance_usd < 0].balance_usd.sum()),
        "over_credit_limit_usd": r2(clients.over_credit_limit_usd.sum()),
        "payables_usd": r2(-acc[(acc.type != "client") & (acc.balance_usd < 0)].balance_usd.sum()),
        "revenue_usd": r2(pnl.revenue_usd.sum()),
        "direct_cost_usd": r2(pnl.direct_cost_usd.sum()),
        "financing_fee_usd": r2(pnl.financing_fee_usd.sum()),
        "gross_margin_usd": r2(pnl.gross_margin_usd.sum()),
        "margin_pct": r2(pnl.gross_margin_usd.sum() / max(pnl.revenue_usd.sum(), 1) * 100),
        "avg_cash_gap_days": r2(pnl.cash_gap_days.mean()),
        "worst_cash_gap_days": int(pnl.cash_gap_days.max()),
        "loans_outstanding_usd": r2(ln.outstanding_usd.sum()),
        "loans_past_due": int((ln.days_past_due > 0).sum()),
        "unapplied_client_money_usd": r2(pay[pay.kind == "client_receipt"].unapplied_usd.sum()),
        "cash_balance_usd": cash["balance_usd"],
        "shipments_total": int(len(pnl)),
        "shipments_in_transit": int((pnl.current_stage != "delivered").sum()),
        "loss_making_shipments": int((pnl.gross_margin_usd < 0).sum()),
    }


def integrity_checks(db: Session) -> list[dict]:
    """Excel CHECKS sayfasının karşılığı: tutarlılık testleri (beklenen 0)."""
    inv, pay = f.invoices(db), f.payments(db)
    over_applied = pay[pay.allocated_usd - pay.amount_usd > f.EPS]
    over_paid = inv[inv.amount_paid_usd - inv.amount_usd > f.EPS]
    cross = r2(inv.amount_usd.sum() - inv.amount_paid_usd.sum() - inv.balance_usd.sum())
    return [
        {"check": "Receivables cross-check", "value": cross, "expected": 0, "ok": abs(cross) < 0.01},
        {"check": "Over-applied payments", "value": len(over_applied), "expected": 0, "ok": over_applied.empty},
        {"check": "Over-paid invoices", "value": len(over_paid), "expected": 0, "ok": over_paid.empty},
        {"check": "Ledger entries", "value": len(f.ledger(db)), "expected": None, "ok": True},
    ]


def monthly(db: Session) -> list[dict]:
    pnl = f.shipment_pnl(db)
    cash = f.cash_box(db)["monthly"].set_index("year_month")
    m = pnl.groupby("year_month").agg(revenue_usd=("revenue_usd", "sum"), cost_usd=("direct_cost_usd", "sum"),
                                      margin_usd=("gross_margin_usd", "sum"), shipments=("shipment_id", "count"),
                                      financing_used_usd=("financing_used_usd", "sum"))
    m = m.join(cash, how="outer").fillna(0).round(2).reset_index().rename(columns={"index": "year_month"})
    return m.to_dict("records")


def top_clients(db: Session, n: int = 10) -> list[dict]:
    acc = f.account_summary(db)
    c = acc[acc.type == "client"].sort_values("total_invoiced_usd", ascending=False).head(n)
    return c[["party_id", "counterparty", "city", "collection_policy", "total_invoiced_usd", "total_received_usd",
              "balance_usd", "credit_limit_usd", "over_credit_limit_usd"]].round(2).to_dict("records")


def ageing(db: Session) -> dict:
    inv = f.invoices(db)
    open_ = inv[inv.balance_usd > f.EPS]
    order = ["Not due", "1-30", "31-60", "61-90", "90+", "Not chased"]
    buckets = open_.groupby("ageing_bucket").balance_usd.sum().reindex(order, fill_value=0).round(2)
    chase = open_[~open_.excluded_from_chasing].pivot_table(index="client", columns="ageing_bucket",
                                                             values="balance_usd", aggfunc="sum", fill_value=0)
    chase["total"] = chase.sum(axis=1)
    chase = chase.sort_values("total", ascending=False).round(2).reset_index()
    return {"buckets": [{"bucket": k, "balance_usd": v} for k, v in buckets.items()],
            "chase_list": chase.to_dict("records")}


def margin_by_city(db: Session) -> list[dict]:
    p = f.shipment_pnl(db)
    g = p.groupby("destination_city").agg(revenue_usd=("revenue_usd", "sum"), margin_usd=("gross_margin_usd", "sum"),
                                           shipments=("shipment_id", "count"))
    g["margin_pct"] = (g.margin_usd / g.revenue_usd.replace(0, np.nan) * 100).fillna(0)
    return g.round(2).sort_values("margin_usd", ascending=False).reset_index().to_dict("records")


def cost_by_stage(db: Session) -> dict:
    b = f.bills(db)
    e = b[b.kind == "expense"]
    by_stage = e.groupby("stage").amount_usd.sum().round(2)
    by_cat = e.groupby(["stage", "category"]).amount_usd.sum().round(2).reset_index()
    return {"by_stage": [{"stage": k, "amount_usd": v} for k, v in by_stage.items()],
            "by_category": by_cat.sort_values("amount_usd", ascending=False).to_dict("records")}


def vendor_performance(db: Session) -> list[dict]:
    b = f.bills(db)
    sh = f.shipment_pnl(db)[["shipment_id", "containers", "gross_margin_usd"]]
    g = b.groupby(["party_id", "party"]).agg(total_billed_usd=("amount_usd", "sum"), paid_usd=("paid_usd", "sum"),
                                             open_usd=("balance_usd", "sum"), documents=("ref", "count"),
                                             shipments=("shipment_id", "nunique")).reset_index()
    # Ortalama sevkiyat başına maliyet ve zarar eden sevkiyat payı
    per = b.merge(sh, on="shipment_id")
    loss = per[per.gross_margin_usd < 0].groupby("party_id").shipment_id.nunique()
    g["loss_shipments"] = g.party_id.map(loss).fillna(0).astype(int)
    g["avg_per_shipment_usd"] = g.total_billed_usd / g.shipments
    return g.round(2).sort_values("total_billed_usd", ascending=False).to_dict("records")


def currency_exposure(db: Session) -> list[dict]:
    inv = f.invoices(db)
    g = inv.groupby(["currency", "settlement_status"]).amount_usd.sum().round(2).reset_index()
    return g.to_dict("records")


def financing(db: Session) -> dict:
    ln = f.loans(db)
    ln["year_month"] = ln.loan_date.dt.strftime("%Y-%m")
    per_month = ln.groupby("year_month").agg(principal_usd=("principal_usd", "sum"), fee_usd=("fee_usd", "sum")).round(2)
    per_fin = ln.groupby(["financier", "status"]).outstanding_usd.sum().round(2).reset_index()
    return {"per_month": per_month.reset_index().to_dict("records"), "per_financier": per_fin.to_dict("records")}


def payment_behaviour(db: Session) -> list[dict]:
    pay = f.payments(db)
    c = pay[pay.kind == "client_receipt"]
    g = c.pivot_table(index="counterparty", columns="method", values="amount_usd", aggfunc="sum", fill_value=0)
    g["total"] = g.sum(axis=1)
    return g.round(2).sort_values("total", ascending=False).reset_index().to_dict("records")
