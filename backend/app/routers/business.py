"""İş uç noktaları: taraflar, sevkiyatlar, faturalar, ödemeler, kasa, krediler."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (STAGES, Loan, Party, Payment, Purchase, SaleInvoice, Shipment, ShipmentEvent,
                      ShipmentExpense, User)
from ..schemas import (ExpenseIn, InvoiceIn, LoanIn, PartyIn, PaymentIn, PurchaseIn, ShipmentIn,
                       StageIn)
from ..security import audit, can_read, can_write
from ..services import finance as f
from ..utils import clean

router = APIRouter(prefix="/api", tags=["business"])
STAGE_DATE_FIELD = {"at_mersin": "ata_mersin", "customs_clearance": "customs_cleared_date",
                    "crossing": "border_crossed_date", "delivered": "delivered_date", "at_origin": "etd_origin"}


def _usd(db: Session, data, on) -> tuple[float, float]:
    rate = data.fx_rate or f.fx_rate(db, data.currency, on)
    if data.currency == "USD":
        rate = 1.0
    return rate, round(data.amount_original / rate, 2)


def _require(db: Session, model, id_: int, label: str):
    obj = db.get(model, id_)
    if not obj:
        raise HTTPException(404, f"{label} bulunamadı")
    return obj


# ---------------------------------------------------------------- taraflar
@router.get("/contacts", dependencies=[Depends(can_read)])
def contacts(db: Session = Depends(get_db)):
    return clean(f.account_summary(db))


@router.get("/contacts/{party_id}", dependencies=[Depends(can_read)])
def contact_detail(party_id: int, db: Session = Depends(get_db)):
    f.party_or_404(db, party_id)
    acc = f.account_summary(db)
    inv = f.invoices(db)
    bl = f.bills(db)
    pay = f.payments(db)
    ln = f.loans(db)
    return clean({"account": acc[acc.party_id == party_id].iloc[0].to_dict(),
                  "ledger": f.ledger(db, party_id),
                  "invoices": inv[inv.client_id == party_id],
                  "bills": bl[bl.party_id == party_id],
                  "payments": pay[pay.party_id == party_id],
                  "loans": ln[ln.financier_id == party_id]})


@router.post("/contacts", status_code=201)
def create_contact(data: PartyIn, request: Request, _: User = Depends(can_write), db: Session = Depends(get_db)):
    p = Party(**data.model_dump())
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Bu isimde bir kayıt zaten var")
    audit(db, request, "create", "party", p.id, p.name)
    return {"id": p.id}


@router.put("/contacts/{party_id}")
def update_contact(party_id: int, data: PartyIn, request: Request, _: User = Depends(can_write),
                   db: Session = Depends(get_db)):
    p = f.party_or_404(db, party_id)
    before = {k: getattr(p, k) for k in data.model_fields}
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    db.commit()
    diff = {k: (before[k], v) for k, v in data.model_dump().items() if before[k] != v}
    audit(db, request, "update", "party", p.id, str(diff))
    return {"id": p.id}


# ---------------------------------------------------------------- sevkiyatlar
@router.get("/shipments", dependencies=[Depends(can_read)])
def shipments(db: Session = Depends(get_db)):
    return clean(f.shipment_pnl(db))


@router.get("/shipments/{shipment_id}", dependencies=[Depends(can_read)])
def shipment_detail(shipment_id: int, db: Session = Depends(get_db)):
    sh = _require(db, Shipment, shipment_id, "Sevkiyat")
    pnl = f.shipment_pnl(db)
    inv, bl, ln = f.invoices(db), f.bills(db), f.loans(db)
    return clean({"pnl": pnl[pnl.shipment_id == shipment_id].iloc[0].to_dict(),
                  "events": [{"stage": e.stage, "event_date": e.event_date, "note": e.note} for e in sh.events],
                  "invoices": inv[inv.shipment_id == shipment_id],
                  "bills": bl[bl.shipment_id == shipment_id],
                  "loans": ln[ln.shipment_id == shipment_id]})


@router.post("/shipments", status_code=201)
def create_shipment(data: ShipmentIn, request: Request, _: User = Depends(can_write), db: Session = Depends(get_db)):
    if db.query(Shipment).filter_by(ref_code=data.ref_code).first():
        raise HTTPException(409, "Bu referans kodu zaten kullanılıyor")
    sh = Shipment(**data.model_dump(), current_stage="at_origin")
    db.add(sh)
    db.flush()
    db.add(ShipmentEvent(shipment_id=sh.id, stage="at_origin", event_date=data.etd_origin))
    db.commit()
    audit(db, request, "create", "shipment", sh.id, sh.ref_code)
    return {"id": sh.id}


@router.post("/shipments/{shipment_id}/stage")
def advance_stage(shipment_id: int, data: StageIn, request: Request, _: User = Depends(can_write),
                  db: Session = Depends(get_db)):
    sh = _require(db, Shipment, shipment_id, "Sevkiyat")
    if STAGES.index(data.stage) <= STAGES.index(sh.current_stage):
        raise HTTPException(400, "Sevkiyat yalnızca ileri bir aşamaya taşınabilir")
    last = max((e.event_date for e in sh.events), default=None)
    if last and data.event_date < last:
        raise HTTPException(400, "Aşama tarihi önceki aşamadan önce olamaz")
    db.add(ShipmentEvent(shipment_id=sh.id, stage=data.stage, event_date=data.event_date, note=data.note))
    sh.current_stage = data.stage
    if data.stage in STAGE_DATE_FIELD:
        setattr(sh, STAGE_DATE_FIELD[data.stage], data.event_date)
    db.commit()
    audit(db, request, "stage", "shipment", sh.id, f"{sh.ref_code} -> {data.stage}")
    return {"ok": True}


@router.post("/shipments/{shipment_id}/expenses", status_code=201)
def add_expense(shipment_id: int, data: ExpenseIn, request: Request, _: User = Depends(can_write),
                db: Session = Depends(get_db)):
    _require(db, Shipment, shipment_id, "Sevkiyat")
    _require(db, Party, data.payee_id, "Tedarikçi")
    rate, usd = _usd(db, data, data.expense_date)
    e = ShipmentExpense(payee_id=data.payee_id, shipment_id=shipment_id, stage=data.stage, category=data.category,
                        expense_date=data.expense_date, currency=data.currency, amount_original=data.amount_original,
                        fx_rate=rate, amount_usd=usd)
    db.add(e)
    db.commit()
    audit(db, request, "create", "expense", e.id, f"{usd} USD")
    return {"id": e.id, "amount_usd": usd}


@router.post("/shipments/{shipment_id}/purchases", status_code=201)
def add_purchase(shipment_id: int, data: PurchaseIn, request: Request, _: User = Depends(can_write),
                 db: Session = Depends(get_db)):
    _require(db, Shipment, shipment_id, "Sevkiyat")
    _require(db, Party, data.vendor_id, "Tedarikçi")
    rate, usd = _usd(db, data, data.purchase_date)
    p = Purchase(vendor_id=data.vendor_id, shipment_id=shipment_id, purchase_date=data.purchase_date,
                 currency=data.currency, amount_original=data.amount_original, fx_rate=rate, amount_usd=usd,
                 due_date=data.due_date, description=data.description)
    db.add(p)
    db.commit()
    audit(db, request, "create", "purchase", p.id, f"{usd} USD")
    return {"id": p.id, "amount_usd": usd}


# ---------------------------------------------------------------- faturalar
@router.get("/invoices", dependencies=[Depends(can_read)])
def list_invoices(db: Session = Depends(get_db)):
    return clean(f.invoices(db))


@router.get("/bills", dependencies=[Depends(can_read)])
def list_bills(db: Session = Depends(get_db)):
    return clean(f.bills(db))


@router.post("/invoices", status_code=201)
def create_invoice(data: InvoiceIn, request: Request, _: User = Depends(can_write), db: Session = Depends(get_db)):
    client = _require(db, Party, data.client_id, "Müşteri")
    if not client.is_client:
        raise HTTPException(400, "Seçilen taraf müşteri değil")
    _require(db, Shipment, data.shipment_id, "Sevkiyat")
    rate, usd = _usd(db, data, data.invoice_date)
    no_chase = client.collection_policy == "no_chase"
    s = SaleInvoice(client_id=data.client_id, shipment_id=data.shipment_id, invoice_date=data.invoice_date,
                    weight_share_kg=data.weight_share_kg, container_share=data.container_share,
                    currency=data.currency, amount_original=data.amount_original, fx_rate=rate, amount_usd=usd,
                    payment_terms_days=0 if no_chase else data.payment_terms_days,
                    due_date=None if no_chase else data.invoice_date + timedelta(days=data.payment_terms_days))
    db.add(s)
    db.flush()
    applied = f.apply_open_credit(db, client.id)  # müşterinin avansı varsa yeni faturaya uygula
    db.commit()
    audit(db, request, "create", "invoice", s.id, f"{usd} USD; credit applied {sum(a.amount_usd for a in applied)}")
    return {"id": s.id, "amount_usd": usd, "credit_applied_usd": round(sum(a.amount_usd for a in applied), 2)}


# ---------------------------------------------------------------- ödemeler
@router.get("/payments", dependencies=[Depends(can_read)])
def list_payments(db: Session = Depends(get_db)):
    return clean(f.payments(db).sort_values(["payment_date", "payment_id"], ascending=False))


@router.post("/payments", status_code=201)
def create_payment(data: PaymentIn, request: Request, user: User = Depends(can_write), db: Session = Depends(get_db)):
    party = _require(db, Party, data.party_id, "Taraf")
    if data.kind == "client_receipt" and not party.is_client:
        raise HTTPException(400, "Tahsilat yalnızca müşteriden alınabilir")
    if data.kind == "vendor_payment" and not party.is_vendor:
        raise HTTPException(400, "Tedarikçi ödemesi yalnızca tedarikçiye yapılabilir")
    if data.kind == "loan_repayment":
        if not party.is_financier:
            raise HTTPException(400, "Kredi geri ödemesi yalnızca finansöre yapılabilir")
        if data.loan_id:
            loan = _require(db, Loan, data.loan_id, "Kredi")
            if loan.financier_id != party.id:
                raise HTTPException(400, "Kredi bu finansöre ait değil")
    rate, usd = _usd(db, data, data.payment_date)
    p = Payment(party_id=party.id, direction="in" if data.kind == "client_receipt" else "out", kind=data.kind,
                payment_date=data.payment_date, currency=data.currency, amount_original=data.amount_original,
                fx_rate=rate, amount_usd=usd, method=data.method, note=data.note, loan_id=data.loan_id,
                created_by=user.username)
    db.add(p)
    db.flush()
    allocs = f.allocate_payment(db, p)
    db.commit()
    allocated = round(sum(a.amount_usd for a in allocs), 2)
    audit(db, request, "create", "payment", p.id, f"{data.kind} {usd} USD allocated {allocated}")
    return {"id": p.id, "amount_usd": usd, "allocated_usd": allocated, "unapplied_usd": round(usd - allocated, 2),
            "allocations": [{"sale_id": a.sale_id, "purchase_id": a.purchase_id, "expense_id": a.expense_id,
                             "loan_id": a.loan_id, "amount_usd": a.amount_usd} for a in allocs]}


# ---------------------------------------------------------------- kasa
@router.get("/cash", dependencies=[Depends(can_read)])
def cash(db: Session = Depends(get_db)):
    return clean(f.cash_box(db))


# ---------------------------------------------------------------- krediler
@router.get("/loans", dependencies=[Depends(can_read)])
def list_loans(db: Session = Depends(get_db)):
    return clean(f.loans(db))


@router.post("/loans", status_code=201)
def create_loan(data: LoanIn, request: Request, user: User = Depends(can_write), db: Session = Depends(get_db)):
    fin = _require(db, Party, data.financier_id, "Finansör")
    if not fin.is_financier:
        raise HTTPException(400, "Seçilen taraf finansör değil")
    if data.shipment_id:
        _require(db, Shipment, data.shipment_id, "Sevkiyat")
    fee = round(data.principal_usd * data.fee_pct / 100, 2)
    loan = Loan(financier_id=fin.id, shipment_id=data.shipment_id, purpose=data.purpose, loan_date=data.loan_date,
                currency="USD", principal_usd=data.principal_usd, fee_pct=data.fee_pct, fee_usd=fee,
                gold_backed=data.gold_backed, gold_price_at_start=data.gold_price_at_start, due_date=data.due_date)
    db.add(loan)
    db.flush()
    db.add(Payment(party_id=fin.id, direction="in", kind="loan_disbursement", payment_date=data.loan_date,
                   currency="USD", amount_original=data.principal_usd, fx_rate=1, amount_usd=data.principal_usd,
                   method=data.method, note=f"loan {loan.id} disbursement", loan_id=loan.id, created_by=user.username))
    db.commit()
    audit(db, request, "create", "loan", loan.id, f"{data.principal_usd} USD fee {fee}")
    return {"id": loan.id, "fee_usd": fee, "total_due_usd": round(data.principal_usd + fee, 2)}


@router.get("/lookups", dependencies=[Depends(can_read)])
def lookups(db: Session = Depends(get_db)):
    parties = db.query(Party).order_by(Party.name).all()
    ships = db.query(Shipment).order_by(Shipment.id.desc()).all()
    return {"parties": [{"id": p.id, "name": p.name, "is_client": p.is_client, "is_vendor": p.is_vendor,
                         "is_financier": p.is_financier, "default_currency": p.default_currency} for p in parties],
            "shipments": [{"id": s.id, "ref_code": s.ref_code, "current_stage": s.current_stage} for s in ships],
            "stages": list(STAGES), "currencies": ["USD", "TRY", "EUR", "SYP"],
            "methods": ["cash", "bank transfer", "hawala", "cheque", "gold"]}
