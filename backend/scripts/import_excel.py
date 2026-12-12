"""Excel'deki örnek veriyi veritabanına aktarır ve demo kullanıcıları oluşturur.

Kullanım:  python -m scripts.import_excel [excel_yolu] [--reset]
Yalnızca normalize sayfalar aktarılır; FLAT / PNL / SUMMARY sayfaları sistem tarafından
yeniden hesaplanır ve doğrulama için CHECKS ile karşılaştırılır (scripts/verify_against_excel.py)."""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import (FxRate, Loan, Party, Payment, PaymentAllocation, Purchase,  # noqa: E402
                        SaleInvoice, Shipment, ShipmentEvent, ShipmentExpense, User)
from app.security import hash_password  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
DEFAULT_XLSX = Path(__file__).resolve().parents[2] / "mersin_syria_logistics_dummy.xlsx"


def _d(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return None
    return pd.to_datetime(v).date()


def _n(v, default=None):
    return default if v is None or pd.isna(v) else v


def _s(v):
    return "" if v is None or pd.isna(v) else str(v)


def run(xlsx: Path, reset: bool = False) -> None:
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    x = pd.read_excel(xlsx, sheet_name=None)
    db = SessionLocal()
    if db.query(Party).count():
        print("Veritabanı zaten dolu. Yeniden yüklemek için --reset kullanın.")
        return

    for r in x["CONTACTS"].itertuples():
        db.add(Party(id=int(r.party_id), name=r.name, phone="+" + str(r.phone).lstrip("+"),
                     country=r.country, city=r.city, is_client=bool(r.is_client),
                     is_vendor=bool(r.is_vendor), is_financier=bool(r.is_financier),
                     default_currency=r.default_currency, collection_policy=r.collection_policy,
                     credit_limit_usd=float(r.credit_limit_usd), relationship_since=str(r.relationship_since)))
    for r in x["SHIPMENT"].itertuples():
        db.add(Shipment(id=int(r.shipment_id), ref_code=r.ref_code, origin_country=r.origin_country,
                        port_of_entry=r.port_of_entry, border_crossing=r.border_crossing,
                        destination_city=r.destination_city, destination_country=r.destination_country,
                        carrier=r.carrier, containers=int(r.containers), weight_kg=float(r.weight_kg),
                        goods_description=r.goods_description, etd_origin=_d(r.etd_origin),
                        ata_mersin=_d(r.ata_mersin), customs_cleared_date=_d(r.customs_cleared_date),
                        border_crossed_date=_d(r.border_crossed_date), delivered_date=_d(r.delivered_date),
                        current_stage=r.current_stage))
    db.flush()
    for r in x["SHIPMENT_STAGE_EVENT"].itertuples():
        db.add(ShipmentEvent(id=int(r.event_id), shipment_id=int(r.shipment_id), stage=r.stage,
                             event_date=_d(r.event_date), note=_s(r.note)))
    for r in x["SALE_INVOICE"].itertuples():
        db.add(SaleInvoice(id=int(r.sale_id), client_id=int(r.client_id), shipment_id=int(r.shipment_id),
                           invoice_date=_d(r.invoice_date), weight_share_kg=float(r.weight_share_kg),
                           container_share=float(r.container_share), currency=r.currency,
                           amount_original=float(r.amount_original), fx_rate=float(r.fx_rate),
                           amount_usd=float(r.amount_usd), payment_terms_days=int(r.payment_terms_days),
                           due_date=_d(r.due_date)))
    for r in x["PURCHASE"].itertuples():
        db.add(Purchase(id=int(r.purchase_id), vendor_id=int(r.vendor_id), shipment_id=int(r.shipment_id),
                        purchase_date=_d(r.purchase_date), currency=r.currency,
                        amount_original=float(r.amount_original), fx_rate=float(r.fx_rate),
                        amount_usd=float(r.amount_usd), due_date=_d(r.due_date), description=_s(r.description)))
    for r in x["SHIPMENT_EXPENSE"].itertuples():
        db.add(ShipmentExpense(id=int(r.expense_id), payee_id=int(r.payee_id), shipment_id=int(r.shipment_id),
                               stage=r.stage, category=r.category, expense_date=_d(r.expense_date),
                               currency=r.currency, amount_original=float(r.amount_original),
                               fx_rate=float(r.fx_rate), amount_usd=float(r.amount_usd)))
    for r in x["LOAN"].itertuples():
        db.add(Loan(id=int(r.loan_id), financier_id=int(r.financier_id),
                    shipment_id=int(r.shipment_id) if not pd.isna(r.shipment_id) else None,
                    purpose=_s(r.purpose), loan_date=_d(r.loan_date), currency=r.currency,
                    principal_usd=float(r.principal_usd), fee_pct=float(r.fee_pct), fee_usd=float(r.fee_usd),
                    gold_backed=str(r.gold_backed).lower() == "yes",
                    gold_price_at_start=_n(r.gold_price_at_start), due_date=_d(r.due_date)))
    db.flush()

    clients = {int(i) for i in x["CONTACTS"].query("is_client == 1").party_id}
    loan_note = re.compile(r"loan (\d+) (disbursement|repayment)")
    for r in x["PAYMENT"].itertuples():
        note = _s(r.note)
        m = loan_note.search(note)
        loan_id = int(m.group(1)) if m else None
        if m:
            kind = "loan_disbursement" if m.group(2) == "disbursement" else "loan_repayment"
        elif r.direction == "in" and int(r.party_id) in clients:
            kind = "client_receipt"
        elif r.direction == "out":
            kind = "vendor_payment"
        else:
            kind = "other_in"
        db.add(Payment(id=int(r.payment_id), party_id=int(r.party_id), direction=r.direction, kind=kind,
                       payment_date=_d(r.payment_date), currency=r.currency,
                       amount_original=float(r.amount_original), fx_rate=float(r.fx_rate),
                       amount_usd=float(r.amount_usd), method=r.method, note=note, loan_id=loan_id))
    db.flush()
    for r in x["PAYMENT_ALLOCATION"].itertuples():
        def opt(v):
            return None if pd.isna(v) else int(v)
        db.add(PaymentAllocation(id=int(r.allocation_id), payment_id=int(r.payment_id), sale_id=opt(r.sale_id),
                                 purchase_id=opt(r.purchase_id), expense_id=opt(r.expense_id),
                                 loan_id=opt(r.loan_id), amount_usd=float(r.amount_usd)))
    for r in x["FX_RATE"].itertuples():
        db.add(FxRate(rate_date=_d(r.rate_date), currency=r.currency, units_per_usd=float(r.units_per_usd)))

    # Demo kullanıcıları (parolalar README'de; üretimde değiştirilmeli)
    for username, name, role, pw in [("admin", "Sistem Yöneticisi", "admin", "Admin#2026Secure"),
                                     ("muhasebe", "Muhasebe Sorumlusu", "accountant", "Muhasebe#2026"),
                                     ("izleyici", "Rapor İzleyici", "viewer", "Izleyici#2026")]:
        db.add(User(username=username, full_name=name, role=role, password_hash=hash_password(pw)))

    db.commit()
    # PostgreSQL'de sıra (sequence) değerlerini açık id'lerden sonra ilerlet
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            for t in Base.metadata.sorted_tables:
                if "id" in t.c and t.c.id.primary_key:
                    conn.exec_driver_sql(
                        f"SELECT setval(pg_get_serial_sequence('{t.name}','id'), "
                        f"COALESCE((SELECT MAX(id) FROM {t.name}),1))")
    counts = {m.__tablename__: db.query(m).count() for m in
              (Party, Shipment, ShipmentEvent, SaleInvoice, Purchase, ShipmentExpense, Loan, Payment,
               PaymentAllocation, FxRate, User)}
    print("Aktarım tamamlandı:", counts)
    db.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    run(Path(args[0]) if args else DEFAULT_XLSX, reset="--reset" in sys.argv)
