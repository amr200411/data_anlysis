from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..security import audit, can_read
from ..services import ai
from ..services import analytics as an
from ..services import finance as f
from ..utils import clean, to_csv

router = APIRouter(prefix="/api", tags=["reports"], dependencies=[Depends(can_read)])

REPORTS = {
    "kpis": lambda db: an.kpis(db),
    "checks": an.integrity_checks,
    "monthly": an.monthly,
    "top-clients": an.top_clients,
    "ageing": an.ageing,
    "margin-by-city": an.margin_by_city,
    "cost-by-stage": an.cost_by_stage,
    "vendors": an.vendor_performance,
    "currency": an.currency_exposure,
    "financing": an.financing,
    "payment-behaviour": an.payment_behaviour,
}

EXPORTS = {
    "invoices": f.invoices, "bills": f.bills, "loans": f.loans, "payments": f.payments,
    "shipments": f.shipment_pnl, "accounts": f.account_summary, "ledger": lambda db: f.ledger(db),
}


@router.get("/reports/{name}")
def report(name: str, db: Session = Depends(get_db)):
    if name not in REPORTS:
        raise HTTPException(404, "Rapor bulunamadı")
    return clean(REPORTS[name](db))


@router.get("/export/{name}.csv")
def export(name: str, request: Request, db: Session = Depends(get_db), user: User = Depends(can_read)):
    if name not in EXPORTS:
        raise HTTPException(404, "Dışa aktarım bulunamadı")
    rows = clean(EXPORTS[name](db))
    audit(db, request, "export", name, "", f"{len(rows)} rows")
    return Response(to_csv(rows), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/ai/summary")
def ai_summary(lang: Literal["tr", "ar"] = "tr", db: Session = Depends(get_db)):
    return clean(ai.summary(db, lang))


@router.get("/ai/alerts")
def ai_alerts(db: Session = Depends(get_db)):
    return clean(ai.alerts(db))


@router.get("/ai/anomalies")
def ai_anomalies(db: Session = Depends(get_db)):
    return clean(ai.anomalies(db))


@router.get("/ai/forecast")
def ai_forecast(months: int = 3, db: Session = Depends(get_db)):
    return clean(ai.forecast(db, max(1, min(months, 12))))
