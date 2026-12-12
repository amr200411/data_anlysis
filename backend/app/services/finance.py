"""Muhasebe çekirdeği: fatura bakiyeleri, yaşlandırma, cari hesap ekstresi, sevkiyat kâr/zararı,
kredi durumu, kasa hareketi ve FIFO ödeme dağıtımı. Tüm tutarlar USD'ye çevrilmiş değerlerle
hesaplanır; orijinal para birimi ve kur her satırda saklanır."""
from datetime import date

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (FxRate, Loan, Party, Payment, PaymentAllocation, Purchase, SaleInvoice,
                      ShipmentExpense)

EPS = 0.005


def _df(db: Session, sql: str, dates: list[str] | None = None, params: dict | None = None) -> pd.DataFrame:
    # Oturumun kendi bağlantısı: henüz commit edilmemiş (flush) kayıtlar da görünür
    df = pd.read_sql_query(sql, db.connection(), params=params)
    for c in dates or []:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def as_of() -> pd.Timestamp:
    return pd.Timestamp(settings.as_of)


# ---------------------------------------------------------------- kur
def fx_rate(db: Session, currency: str, on: date) -> float:
    if currency == "USD":
        return 1.0
    row = db.execute(select(FxRate).where(FxRate.currency == currency, FxRate.rate_date <= on)
                     .order_by(FxRate.rate_date.desc()).limit(1)).scalar_one_or_none()
    if row is None:
        row = db.execute(select(FxRate).where(FxRate.currency == currency)
                         .order_by(FxRate.rate_date).limit(1)).scalar_one_or_none()
    if row is None:
        raise HTTPException(400, f"{currency} için kur bulunamadı")
    return row.units_per_usd


# ---------------------------------------------------------------- faturalar
def _ageing(days: int, policy: str, has_due: bool) -> str:
    if policy == "no_chase" or not has_due:
        return "Not chased"
    if days <= 0:
        return "Not due"
    if days <= 30:
        return "1-30"
    if days <= 60:
        return "31-60"
    if days <= 90:
        return "61-90"
    return "90+"


def invoices(db: Session) -> pd.DataFrame:
    df = _df(db, """
        SELECT s.id AS sale_id, s.invoice_date, s.due_date, s.currency, s.amount_original, s.fx_rate,
               s.amount_usd, s.payment_terms_days, s.client_id, p.name AS client, p.collection_policy,
               sh.id AS shipment_id, sh.ref_code AS shipment_ref, sh.destination_city, sh.current_stage,
               sh.goods_description AS goods,
               COALESCE((SELECT SUM(a.amount_usd) FROM payment_allocations a WHERE a.sale_id = s.id), 0)
                 AS amount_paid_usd
        FROM sale_invoices s JOIN parties p ON p.id = s.client_id JOIN shipments sh ON sh.id = s.shipment_id
        ORDER BY s.id""", ["invoice_date", "due_date"])
    df["invoice_ref"] = "SALE-" + df.sale_id.astype(str)
    df["balance_usd"] = (df.amount_usd - df.amount_paid_usd).round(2)
    df["settlement_status"] = np.where(df.balance_usd <= EPS, "Settled",
                                       np.where(df.amount_paid_usd > EPS, "Partially paid", "Open"))
    today = as_of()
    overdue = (today - df.due_date).dt.days.fillna(0).astype(int)
    df["days_overdue"] = np.where((df.balance_usd > EPS) & df.due_date.notna(), overdue.clip(lower=0), 0)
    df["ageing_bucket"] = [
        "Settled" if b <= EPS else _ageing(int(d), pol, pd.notna(due))
        for b, d, pol, due in zip(df.balance_usd, df.days_overdue, df.collection_policy, df.due_date)]
    df["excluded_from_chasing"] = df.collection_policy.eq("no_chase")
    return df


def bills(db: Session) -> pd.DataFrame:
    """Tedarikçi borçları: satın almalar + sevkiyat masrafları (tek tabloda)."""
    pur = _df(db, """
        SELECT 'PUR-' || p.id AS ref, 'purchase' AS kind, p.id AS doc_id, p.purchase_date AS doc_date,
               p.due_date, p.vendor_id AS party_id, v.name AS party, p.shipment_id, sh.ref_code AS shipment_ref,
               p.description AS category, NULL AS stage, p.currency, p.amount_original, p.amount_usd,
               COALESCE((SELECT SUM(a.amount_usd) FROM payment_allocations a WHERE a.purchase_id = p.id), 0) AS paid_usd
        FROM purchases p JOIN parties v ON v.id = p.vendor_id JOIN shipments sh ON sh.id = p.shipment_id""",
              ["doc_date", "due_date"])
    exp = _df(db, """
        SELECT 'EXP-' || e.id AS ref, 'expense' AS kind, e.id AS doc_id, e.expense_date AS doc_date,
               NULL AS due_date, e.payee_id AS party_id, v.name AS party, e.shipment_id, sh.ref_code AS shipment_ref,
               e.category, e.stage, e.currency, e.amount_original, e.amount_usd,
               COALESCE((SELECT SUM(a.amount_usd) FROM payment_allocations a WHERE a.expense_id = e.id), 0) AS paid_usd
        FROM shipment_expenses e JOIN parties v ON v.id = e.payee_id JOIN shipments sh ON sh.id = e.shipment_id""",
              ["doc_date", "due_date"])
    df = pd.concat([pur, exp], ignore_index=True)
    df["balance_usd"] = (df.amount_usd - df.paid_usd).round(2)
    return df.sort_values(["doc_date", "ref"]).reset_index(drop=True)


def loans(db: Session) -> pd.DataFrame:
    df = _df(db, """
        SELECT l.id AS loan_id, l.financier_id, p.name AS financier, p.country, l.shipment_id,
               sh.ref_code AS shipment_ref, l.purpose, l.loan_date, l.due_date, l.principal_usd, l.fee_pct,
               l.fee_usd, l.gold_backed, l.gold_price_at_start,
               COALESCE((SELECT SUM(a.amount_usd) FROM payment_allocations a WHERE a.loan_id = l.id), 0) AS repaid_usd
        FROM loans l JOIN parties p ON p.id = l.financier_id LEFT JOIN shipments sh ON sh.id = l.shipment_id
        ORDER BY l.id""", ["loan_date", "due_date"])
    df["total_due_usd"] = (df.principal_usd + df.fee_usd).round(2)
    df["outstanding_usd"] = (df.total_due_usd - df.repaid_usd).round(2)
    df["status"] = np.where(df.outstanding_usd <= EPS, "Repaid",
                            np.where(df.repaid_usd > EPS, "Partly repaid", "Outstanding"))
    late = (as_of() - df.due_date).dt.days.fillna(0).astype(int).clip(lower=0)
    df["days_past_due"] = np.where(df.outstanding_usd > EPS, late, 0)
    return df


def payments(db: Session) -> pd.DataFrame:
    df = _df(db, """
        SELECT pm.id AS payment_id, pm.payment_date, pm.party_id, p.name AS counterparty, pm.direction, pm.kind,
               pm.method, pm.currency, pm.amount_original, pm.fx_rate, pm.amount_usd, pm.note, pm.loan_id,
               pm.created_by,
               COALESCE((SELECT SUM(a.amount_usd) FROM payment_allocations a WHERE a.payment_id = pm.id), 0)
                 AS allocated_usd
        FROM payments pm JOIN parties p ON p.id = pm.party_id ORDER BY pm.payment_date, pm.id""",
              ["payment_date"])
    # Kredi kullanımı (giriş) bir faturaya dağıtılmaz; kredinin kendisini temsil eder
    df["unapplied_usd"] = np.where(df.kind == "loan_disbursement", 0,
                                   (df.amount_usd - df.allocated_usd).round(2))
    df["application_status"] = np.where(
        df.kind == "loan_disbursement", "Loan",
        np.where(df.unapplied_usd <= EPS, "Fully applied",
                 np.where(df.allocated_usd > EPS, "Partly applied", "Unapplied / on account")))
    return df


# ---------------------------------------------------------------- cari hesap
def ledger(db: Session, party_id: int | None = None) -> pd.DataFrame:
    """Borç (+): karşı taraf bize borçlanır. Alacak (−): biz borçlanırız.
    Bakiye > 0 → bize borçlu; bakiye < 0 → biz borçluyuz / müşteri alacaklı (avans)."""
    inv, bl, ln, pay = invoices(db), bills(db), loans(db), payments(db)
    rows = []
    rows.append(pd.DataFrame({"party_id": inv.client_id, "entry_date": inv.invoice_date, "entry_type": "Invoice",
                              "reference": inv.invoice_ref, "shipment_ref": inv.shipment_ref,
                              "debit_usd": inv.amount_usd, "credit_usd": 0.0}))
    rows.append(pd.DataFrame({"party_id": bl.party_id, "entry_date": bl.doc_date, "entry_type": "Vendor bill",
                              "reference": bl.ref, "shipment_ref": bl.shipment_ref,
                              "debit_usd": 0.0, "credit_usd": bl.amount_usd}))
    rows.append(pd.DataFrame({"party_id": ln.financier_id, "entry_date": ln.loan_date, "entry_type": "Loan received",
                              "reference": "LOAN-" + ln.loan_id.astype(str), "shipment_ref": ln.shipment_ref,
                              "debit_usd": 0.0, "credit_usd": ln.total_due_usd}))
    p = pay[pay.kind != "loan_disbursement"]
    rows.append(pd.DataFrame({"party_id": p.party_id, "entry_date": p.payment_date,
                              "entry_type": np.where(p.direction == "in", "Payment received", "Payment made"),
                              "reference": "PAY-" + p.payment_id.astype(str), "shipment_ref": None,
                              "debit_usd": np.where(p.direction == "out", p.amount_usd, 0.0),
                              "credit_usd": np.where(p.direction == "in", p.amount_usd, 0.0)}))
    df = pd.concat([r for r in rows if len(r)], ignore_index=True)
    if party_id is not None:
        df = df[df.party_id == party_id]
    df = df.sort_values(["party_id", "entry_date", "reference"], kind="stable").reset_index(drop=True)
    df["running_balance_usd"] = (df.debit_usd - df.credit_usd).groupby(df.party_id).cumsum().round(2)
    return df


def position_label(balance: float) -> str:
    if balance > EPS:
        return "Owes us"
    if balance < -EPS:
        return "We owe / in credit"
    return "Settled"


def account_summary(db: Session) -> pd.DataFrame:
    parties = _df(db, "SELECT * FROM parties ORDER BY id")
    led = ledger(db)
    inv = invoices(db)
    agg = led.groupby("party_id").agg(total_debit_usd=("debit_usd", "sum"), total_credit_usd=("credit_usd", "sum"))
    df = parties.merge(agg, left_on="id", right_index=True, how="left").fillna(
        {"total_debit_usd": 0, "total_credit_usd": 0})
    df["balance_usd"] = (df.total_debit_usd - df.total_credit_usd).round(2)
    df["type"] = np.where(df.is_client == 1, "client", np.where(df.is_vendor == 1, "vendor", "financier"))
    df["position"] = df.balance_usd.map(position_label)
    inv_tot = inv.groupby("client_id").agg(total_invoiced_usd=("amount_usd", "sum"),
                                           total_received_usd=("amount_paid_usd", "sum"))
    df = df.merge(inv_tot, left_on="id", right_index=True, how="left").fillna(
        {"total_invoiced_usd": 0, "total_received_usd": 0})
    open_inv = inv[inv.balance_usd > EPS].groupby("client_id").invoice_date.min()
    df["days_since_oldest_unpaid"] = df.id.map((as_of() - open_inv).dt.days).fillna(0).astype(int)
    df["over_credit_limit_usd"] = np.where((df.type == "client") & (df.collection_policy != "no_chase")
                                           & (df.credit_limit_usd > 0),
                                           (df.balance_usd - df.credit_limit_usd).clip(lower=0), 0).round(2)
    return df.rename(columns={"id": "party_id", "name": "counterparty"})


# ---------------------------------------------------------------- sevkiyat kâr/zarar
def shipment_pnl(db: Session) -> pd.DataFrame:
    sh = _df(db, "SELECT * FROM shipments ORDER BY id",
             ["etd_origin", "ata_mersin", "customs_cleared_date", "border_crossed_date", "delivered_date"])
    inv, bl, ln = invoices(db), bills(db), loans(db)
    inv["chased_open_usd"] = np.where(inv.excluded_from_chasing, 0.0, inv.balance_usd)
    rev = inv.groupby("shipment_id").agg(revenue_usd=("amount_usd", "sum"), amount_paid_usd=("amount_paid_usd", "sum"),
                                         open_balance_usd=("balance_usd", "sum"),
                                         chased_open_usd=("chased_open_usd", "sum"))
    cost = bl.groupby("shipment_id").amount_usd.sum().rename("direct_cost_usd")
    fin = ln.groupby("shipment_id").agg(financing_fee_usd=("fee_usd", "sum"), financing_used_usd=("principal_usd", "sum"))
    alloc = _df(db, """
        SELECT pm.payment_date, pm.direction, COALESCE(s.shipment_id, pu.shipment_id, e.shipment_id) AS shipment_id
        FROM payment_allocations a JOIN payments pm ON pm.id = a.payment_id
        LEFT JOIN sale_invoices s ON s.id = a.sale_id LEFT JOIN purchases pu ON pu.id = a.purchase_id
        LEFT JOIN shipment_expenses e ON e.id = a.expense_id
        WHERE a.loan_id IS NULL""", ["payment_date"])
    first_out = alloc[alloc.direction == "out"].groupby("shipment_id").payment_date.min().rename("first_vendor_payment")
    last_in = alloc[alloc.direction == "in"].groupby("shipment_id").payment_date.max().rename("last_client_payment")
    df = sh.rename(columns={"id": "shipment_id", "ref_code": "shipment_ref"})
    for part in (rev, cost, fin, first_out, last_in):
        df = df.merge(part, left_on="shipment_id", right_index=True, how="left")
    num = ["revenue_usd", "amount_paid_usd", "open_balance_usd", "chased_open_usd", "direct_cost_usd", "financing_fee_usd",
           "financing_used_usd"]
    df[num] = df[num].fillna(0).round(2)
    df["gross_margin_usd"] = (df.revenue_usd - df.direct_cost_usd - df.financing_fee_usd).round(2)
    df["margin_pct"] = np.where(df.revenue_usd > 0, (df.gross_margin_usd / df.revenue_usd).round(4), 0)
    # "Tahsil edildi": takip edilen faturalar kapandı (no_chase güvenilir müşteriler hariç)
    df["fully_collected"] = (df.chased_open_usd <= EPS) & (df.revenue_usd > 0) & df.last_client_payment.notna()
    end = df.last_client_payment.where(df.fully_collected, as_of())
    df["cash_gap_days"] = (end - df.first_vendor_payment).dt.days.fillna(0).clip(lower=0).astype(int)
    df["year_month"] = df.etd_origin.dt.strftime("%Y-%m")
    return df


# ---------------------------------------------------------------- kasa
def cash_box(db: Session) -> dict:
    pay = payments(db)
    pay["signed_usd"] = np.where(pay.direction == "in", pay.amount_usd, -pay.amount_usd)
    pay["signed_original"] = np.where(pay.direction == "in", pay.amount_original, -pay.amount_original)
    pay = pay.sort_values(["payment_date", "payment_id"])
    pay["running_balance_usd"] = pay.signed_usd.cumsum().round(2)
    pay["in_usd"] = np.where(pay.direction == "in", pay.amount_usd, 0.0)
    pay["out_usd"] = np.where(pay.direction == "out", pay.amount_usd, 0.0)
    by_method = pay.groupby("method")[["in_usd", "out_usd", "signed_usd"]].sum().round(2) \
        .rename(columns={"signed_usd": "net_usd"}).reset_index()
    by_cur = pay.groupby("currency").agg(net_original=("signed_original", "sum"),
                                         net_usd=("signed_usd", "sum")).round(2).reset_index()
    pay["year_month"] = pay.payment_date.dt.strftime("%Y-%m")
    monthly = pay.groupby(["year_month", "direction"]).amount_usd.sum().unstack(fill_value=0)
    monthly = monthly.reindex(columns=["in", "out"], fill_value=0).rename(columns={"in": "in_usd", "out": "out_usd"})
    monthly["net_usd"] = monthly.in_usd - monthly.out_usd
    monthly = monthly.round(2).reset_index()
    return {"balance_usd": round(float(pay.signed_usd.sum()), 2),
            "total_in_usd": round(float(pay[pay.direction == "in"].amount_usd.sum()), 2),
            "total_out_usd": round(float(pay[pay.direction == "out"].amount_usd.sum()), 2),
            "by_method": by_method, "by_currency": by_cur, "monthly": monthly,
            "movements": pay.sort_values(["payment_date", "payment_id"], ascending=False)}


# ---------------------------------------------------------------- FIFO dağıtım
def allocate_payment(db: Session, payment: Payment) -> list[PaymentAllocation]:
    """Ödemeyi en eski açık belgeden başlayarak dağıtır (FIFO). Artan kısım dağıtılmamış
    (avans/alacak) olarak kalır ve müşterinin bir sonraki faturasında otomatik kullanılır."""
    remaining = payment.amount_usd - sum(a.amount_usd for a in db.query(PaymentAllocation)
                                         .filter_by(payment_id=payment.id))
    created = []

    def take(balance: float, **target) -> None:
        nonlocal remaining
        amt = round(min(remaining, balance), 2)
        if amt > EPS:
            a = PaymentAllocation(payment_id=payment.id, amount_usd=amt, **target)
            db.add(a)
            created.append(a)
            remaining = round(remaining - amt, 2)

    if payment.kind == "client_receipt":
        inv = invoices(db)
        for r in inv[(inv.client_id == payment.party_id) & (inv.balance_usd > EPS)] \
                .sort_values(["invoice_date", "sale_id"]).itertuples():
            if remaining <= EPS:
                break
            take(r.balance_usd, sale_id=int(r.sale_id))
    elif payment.kind == "vendor_payment":
        bl = bills(db)
        for r in bl[(bl.party_id == payment.party_id) & (bl.balance_usd > EPS)].itertuples():
            if remaining <= EPS:
                break
            key = "purchase_id" if r.kind == "purchase" else "expense_id"
            take(r.balance_usd, **{key: int(r.doc_id)})
    elif payment.kind == "loan_repayment":
        ln = loans(db)
        ln = ln[(ln.financier_id == payment.party_id) & (ln.outstanding_usd > EPS)]
        if payment.loan_id:
            ln = ln[ln.loan_id == payment.loan_id]
        for r in ln.sort_values(["loan_date", "loan_id"]).itertuples():
            if remaining <= EPS:
                break
            take(r.outstanding_usd, loan_id=int(r.loan_id))
    db.flush()
    return created


def apply_open_credit(db: Session, client_id: int) -> list[PaymentAllocation]:
    """Yeni fatura sonrası: müşterinin dağıtılmamış ödemelerini yeni açık faturalara uygula."""
    created = []
    open_pays = (db.query(Payment).filter_by(party_id=client_id, kind="client_receipt")
                 .order_by(Payment.payment_date, Payment.id).all())
    for p in open_pays:
        created += allocate_payment(db, p)
    return created


def party_or_404(db: Session, party_id: int) -> Party:
    p = db.get(Party, party_id)
    if not p:
        raise HTTPException(404, "Kayıt bulunamadı")
    return p


__all__ = ["invoices", "bills", "loans", "payments", "ledger", "account_summary", "shipment_pnl",
           "cash_box", "allocate_payment", "apply_open_credit", "fx_rate", "as_of", "party_or_404",
           "SaleInvoice", "Purchase", "ShipmentExpense", "Loan"]
