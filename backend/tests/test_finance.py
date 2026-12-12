"""Muhasebe testleri: Excel'deki değerlerle uyum, FIFO dağıtım, avans (alacak) kullanımı, kredi."""
import pandas as pd
import pytest

from scripts.import_excel import DEFAULT_XLSX


@pytest.fixture(scope="module")
def xl():
    return pd.read_excel(DEFAULT_XLSX, sheet_name=None)


def test_kpis_match_excel(client, viewer, xl):
    k = client.get("/api/reports/kpis", headers=viewer).json()
    inv = xl["INVOICE_FLAT"]
    assert k["total_invoiced_usd"] == pytest.approx(inv.amount_usd.sum(), abs=0.01)
    assert k["collected_usd"] == pytest.approx(inv.amount_paid_usd.sum(), abs=0.01)
    assert k["open_receivables_usd"] == pytest.approx(inv.balance_usd.sum(), abs=0.01)
    assert k["chase_receivables_usd"] == pytest.approx(inv[inv.excluded_from_chasing == "No"].balance_usd.sum(), abs=0.01)
    assert k["gross_margin_usd"] == pytest.approx(xl["SHIPMENT_PNL"].gross_margin_usd.sum(), abs=0.01)
    assert k["loans_outstanding_usd"] == pytest.approx(xl["LOAN_STATUS"].outstanding_usd.sum(), abs=0.01)


def test_account_balances_match_excel(client, viewer, xl):
    rows = {r["counterparty"]: r["balance_usd"] for r in client.get("/api/contacts", headers=viewer).json()}
    for r in xl["ACCOUNT_SUMMARY"].itertuples():
        assert rows[r.counterparty] == pytest.approx(r.balance_usd, abs=0.01), r.counterparty


def test_integrity_checks_pass(client, viewer):
    for c in client.get("/api/reports/checks", headers=viewer).json():
        assert c["ok"], c


def _new_client(client, h, name):
    r = client.post("/api/contacts", json={"name": name, "is_client": True, "credit_limit_usd": 50000}, headers=h)
    return r.json()["id"]


def test_fifo_allocation_and_overpayment_credit(client, accountant):
    """Fikir dosyasındaki örnek: 2.000 + 6.000 + 10.000 = 18.000; 15.000 ödendi → 3.000 kalan."""
    cid = _new_client(client, accountant, "Example Trader")
    for i, amt in enumerate([2000, 6000, 10000]):
        r = client.post("/api/invoices", json={"client_id": cid, "shipment_id": 1, "invoice_date": f"2026-10-0{i + 1}",
                                               "amount_original": amt, "payment_terms_days": 30}, headers=accountant)
        assert r.status_code == 201, r.text
    r = client.post("/api/payments", json={"party_id": cid, "kind": "client_receipt", "payment_date": "2026-10-20",
                                           "method": "cash", "amount_original": 15000}, headers=accountant).json()
    assert r["allocated_usd"] == 15000 and r["unapplied_usd"] == 0
    # FIFO: önce en eski 2.000 ve 6.000 kapanır, 10.000'lik faturaya 7.000 gider
    assert [a["amount_usd"] for a in r["allocations"]] == [2000, 6000, 7000]
    acc = client.get(f"/api/contacts/{cid}", headers=accountant).json()
    assert acc["account"]["balance_usd"] == 3000
    assert acc["ledger"][-1]["running_balance_usd"] == 3000

    # Fazla ödeme → 1.000 avans kalır, sonraki faturada otomatik kullanılır
    r = client.post("/api/payments", json={"party_id": cid, "kind": "client_receipt", "payment_date": "2026-10-25",
                                           "method": "hawala", "amount_original": 4000}, headers=accountant).json()
    assert r["unapplied_usd"] == 1000
    acc = client.get(f"/api/contacts/{cid}", headers=accountant).json()
    assert acc["account"]["balance_usd"] == -1000  # müşteri alacaklı
    r = client.post("/api/invoices", json={"client_id": cid, "shipment_id": 1, "invoice_date": "2026-10-28",
                                           "amount_original": 2500}, headers=accountant).json()
    assert r["credit_applied_usd"] == 1000
    acc = client.get(f"/api/contacts/{cid}", headers=accountant).json()
    assert acc["account"]["balance_usd"] == 1500


def test_foreign_currency_invoice_uses_fx_table(client, accountant):
    cid = _new_client(client, accountant, "Lira Trader")
    r = client.post("/api/invoices", json={"client_id": cid, "shipment_id": 2, "invoice_date": "2026-06-10",
                                           "currency": "TRY", "amount_original": 100000}, headers=accountant).json()
    assert 1500 < r["amount_usd"] < 3000  # ~41-43 TRY/USD


def test_loan_and_repayment(client, accountant):
    r = client.post("/api/loans", json={"financier_id": 28, "loan_date": "2026-10-01", "due_date": "2026-12-01",
                                        "principal_usd": 10000, "fee_pct": 2}, headers=accountant).json()
    assert r["total_due_usd"] == 10200
    lid = r["id"]
    p = client.post("/api/payments", json={"party_id": 28, "kind": "loan_repayment", "loan_id": lid,
                                           "payment_date": "2026-10-15", "method": "bank transfer",
                                           "amount_original": 4000}, headers=accountant).json()
    assert p["allocated_usd"] == 4000
    loan = next(x for x in client.get("/api/loans", headers=accountant).json() if x["loan_id"] == lid)
    assert loan["outstanding_usd"] == 6200 and loan["status"] == "Partly repaid"


def test_wrong_party_type_rejected(client, accountant):
    r = client.post("/api/payments", json={"party_id": 17, "kind": "client_receipt", "payment_date": "2026-10-01",
                                           "method": "cash", "amount_original": 100}, headers=accountant)
    assert r.status_code == 400


def test_ai_endpoints(client, viewer):
    assert client.get("/api/ai/alerts", headers=viewer).json()
    an = client.get("/api/ai/anomalies", headers=viewer).json()
    assert all(a["severity"] in ("high", "medium", "low") for a in an)
    fc = client.get("/api/ai/forecast", headers=viewer).json()
    assert len(fc["forecast"]) == 3
    for lang in ("tr", "ar"):
        s = client.get(f"/api/ai/summary?lang={lang}", headers=viewer).json()
        assert len(s["paragraphs"]) == 5
