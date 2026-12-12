"""Veritabanı modeli. Excel dosyasındaki normalize tablolarla birebir uyumludur:
CONTACTS, SHIPMENT, SHIPMENT_STAGE_EVENT, SALE_INVOICE, PURCHASE, SHIPMENT_EXPENSE,
LOAN, PAYMENT, PAYMENT_ALLOCATION, FX_RATE. Düz (FLAT/PNL/SUMMARY) sayfalar veritabanında
tutulmaz; servis katmanı bunları bu tablolardan hesaplar."""
from datetime import date, datetime, timezone

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

CURRENCIES = ("USD", "TRY", "EUR", "SYP")
STAGES = ("at_origin", "at_sea", "at_mersin", "customs_clearance", "crossing", "delivered")
METHODS = ("cash", "bank transfer", "hawala", "cheque", "gold")
POLICIES = ("standard", "relationship", "no_chase")
ROLES = ("admin", "accountant", "viewer")


# ---------------------------------------------------------------- güvenlik tabloları
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(100), default="")
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="viewer")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (CheckConstraint(f"role IN {ROLES}", name="ck_user_role"),)


class RevokedToken(Base):
    """Çıkış yapılan JWT'lerin kimliği (jti) — süresi dolana kadar geçersiz sayılır."""
    __tablename__ = "revoked_tokens"
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    username: Mapped[str] = mapped_column(String(50), default="-")
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(40), default="")
    entity_id: Mapped[str] = mapped_column(String(40), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    success: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------------------------------------------------------------- iş tabloları
class Party(Base):
    """Müşteri, tedarikçi veya finansör (bir taraf birden fazla rol taşıyabilir)."""
    __tablename__ = "parties"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    phone: Mapped[str] = mapped_column(String(30), default="")
    country: Mapped[str] = mapped_column(String(60), default="")
    city: Mapped[str] = mapped_column(String(60), default="")
    is_client: Mapped[bool] = mapped_column(Boolean, default=False)
    is_vendor: Mapped[bool] = mapped_column(Boolean, default=False)
    is_financier: Mapped[bool] = mapped_column(Boolean, default=False)
    default_currency: Mapped[str] = mapped_column(String(3), default="USD")
    collection_policy: Mapped[str] = mapped_column(String(20), default="standard")
    credit_limit_usd: Mapped[float] = mapped_column(Float, default=0)
    relationship_since: Mapped[str] = mapped_column(String(10), default="")


class Shipment(Base):
    __tablename__ = "shipments"
    id: Mapped[int] = mapped_column(primary_key=True)
    ref_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    origin_country: Mapped[str] = mapped_column(String(60))
    port_of_entry: Mapped[str] = mapped_column(String(60), default="Mersin")
    border_crossing: Mapped[str] = mapped_column(String(60), default="")
    destination_city: Mapped[str] = mapped_column(String(60))
    destination_country: Mapped[str] = mapped_column(String(60), default="Syria")
    carrier: Mapped[str] = mapped_column(String(120), default="")
    containers: Mapped[int] = mapped_column(Integer, default=1)
    weight_kg: Mapped[float] = mapped_column(Float, default=0)
    goods_description: Mapped[str] = mapped_column(String(120), default="")
    etd_origin: Mapped[date | None] = mapped_column(Date, nullable=True)
    ata_mersin: Mapped[date | None] = mapped_column(Date, nullable=True)
    customs_cleared_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    border_crossed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivered_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    current_stage: Mapped[str] = mapped_column(String(30), default="at_origin")
    events: Mapped[list["ShipmentEvent"]] = relationship(back_populates="shipment",
                                                         order_by="ShipmentEvent.event_date")


class ShipmentEvent(Base):
    __tablename__ = "shipment_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id"), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    event_date: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(Text, default="")
    shipment: Mapped[Shipment] = relationship(back_populates="events")


class SaleInvoice(Base):
    __tablename__ = "sale_invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), index=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id"), index=True)
    invoice_date: Mapped[date] = mapped_column(Date)
    weight_share_kg: Mapped[float] = mapped_column(Float, default=0)
    container_share: Mapped[float] = mapped_column(Float, default=0)
    currency: Mapped[str] = mapped_column(String(3))
    amount_original: Mapped[float] = mapped_column(Float)
    fx_rate: Mapped[float] = mapped_column(Float)
    amount_usd: Mapped[float] = mapped_column(Float)
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    __table_args__ = (CheckConstraint("amount_usd > 0", name="ck_sale_pos"),)


class Purchase(Base):
    __tablename__ = "purchases"
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), index=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id"), index=True)
    purchase_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    amount_original: Mapped[float] = mapped_column(Float)
    fx_rate: Mapped[float] = mapped_column(Float)
    amount_usd: Mapped[float] = mapped_column(Float)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    description: Mapped[str] = mapped_column(String(120), default="")


class ShipmentExpense(Base):
    __tablename__ = "shipment_expenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    payee_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), index=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id"), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    category: Mapped[str] = mapped_column(String(60))
    expense_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    amount_original: Mapped[float] = mapped_column(Float)
    fx_rate: Mapped[float] = mapped_column(Float)
    amount_usd: Mapped[float] = mapped_column(Float)


class Loan(Base):
    __tablename__ = "loans"
    id: Mapped[int] = mapped_column(primary_key=True)
    financier_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), index=True)
    shipment_id: Mapped[int | None] = mapped_column(ForeignKey("shipments.id"), nullable=True)
    purpose: Mapped[str] = mapped_column(String(120), default="")
    loan_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    principal_usd: Mapped[float] = mapped_column(Float)
    fee_pct: Mapped[float] = mapped_column(Float, default=0)
    fee_usd: Mapped[float] = mapped_column(Float, default=0)
    gold_backed: Mapped[bool] = mapped_column(Boolean, default=False)
    gold_price_at_start: Mapped[float | None] = mapped_column(Float, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    party_id: Mapped[int] = mapped_column(ForeignKey("parties.id"), index=True)
    direction: Mapped[str] = mapped_column(String(3))  # in / out
    kind: Mapped[str] = mapped_column(String(30))  # client_receipt, vendor_payment, loan_disbursement, loan_repayment
    payment_date: Mapped[date] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(3))
    amount_original: Mapped[float] = mapped_column(Float)
    fx_rate: Mapped[float] = mapped_column(Float)
    amount_usd: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")
    loan_id: Mapped[int | None] = mapped_column(ForeignKey("loans.id"), nullable=True)
    created_by: Mapped[str] = mapped_column(String(50), default="import")
    __table_args__ = (CheckConstraint("amount_usd > 0", name="ck_pay_pos"),
                      CheckConstraint("direction IN ('in','out')", name="ck_pay_dir"))


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"), index=True)
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sale_invoices.id"), nullable=True)
    purchase_id: Mapped[int | None] = mapped_column(ForeignKey("purchases.id"), nullable=True)
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("shipment_expenses.id"), nullable=True)
    loan_id: Mapped[int | None] = mapped_column(ForeignKey("loans.id"), nullable=True)
    amount_usd: Mapped[float] = mapped_column(Float)
    __table_args__ = (CheckConstraint("amount_usd > 0", name="ck_alloc_pos"),)


class FxRate(Base):
    __tablename__ = "fx_rates"
    id: Mapped[int] = mapped_column(primary_key=True)
    rate_date: Mapped[date] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(3))
    units_per_usd: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint("rate_date", "currency"),)
