"""Girdi doğrulama şemaları. Her alan tip, uzunluk ve aralık kısıtlarıyla doğrulanır;
bilinmeyen alanlar reddedilir (extra='forbid') — toplu atama (mass assignment) saldırısına karşı."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Currency = Literal["USD", "TRY", "EUR", "SYP"]
Method = Literal["cash", "bank transfer", "hawala", "cheque", "gold"]
Stage = Literal["at_origin", "at_sea", "at_mersin", "customs_clearance", "crossing", "delivered"]
Policy = Literal["standard", "relationship", "no_chase"]
Role = Literal["admin", "accountant", "viewer"]

SafeText = Field(default="", max_length=200)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(Strict):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=128)


class PasswordChangeIn(Strict):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


class UserCreate(Strict):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(default="", max_length=100)
    password: str = Field(max_length=128)
    role: Role = "viewer"


class UserUpdate(Strict):
    role: Role | None = None
    is_active: bool | None = None
    unlock: bool | None = None
    full_name: str | None = Field(default=None, max_length=100)


class PartyIn(Strict):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(default="", max_length=30, pattern=r"^[+0-9 ()-]*$")
    country: str = Field(default="", max_length=60)
    city: str = Field(default="", max_length=60)
    is_client: bool = False
    is_vendor: bool = False
    is_financier: bool = False
    default_currency: Currency = "USD"
    collection_policy: Policy = "standard"
    credit_limit_usd: float = Field(default=0, ge=0, le=1e9)
    relationship_since: str = Field(default="", max_length=10)


class ShipmentIn(Strict):
    ref_code: str = Field(min_length=3, max_length=20, pattern=r"^[A-Z0-9-]+$")
    origin_country: str = Field(min_length=2, max_length=60)
    border_crossing: str = Field(default="", max_length=60)
    destination_city: str = Field(min_length=2, max_length=60)
    carrier: str = Field(default="", max_length=120)
    containers: int = Field(default=1, ge=1, le=500)
    weight_kg: float = Field(default=0, ge=0, le=1e8)
    goods_description: str = Field(default="", max_length=120)
    etd_origin: date


class StageIn(Strict):
    stage: Stage
    event_date: date
    note: str = SafeText


class AmountDoc(Strict):
    currency: Currency = "USD"
    amount_original: float = Field(gt=0, le=1e13)
    fx_rate: float | None = Field(default=None, gt=0, le=1e7)


class InvoiceIn(AmountDoc):
    client_id: int = Field(gt=0)
    shipment_id: int = Field(gt=0)
    invoice_date: date
    payment_terms_days: int = Field(default=30, ge=0, le=365)
    weight_share_kg: float = Field(default=0, ge=0)
    container_share: float = Field(default=0, ge=0)


class ExpenseIn(AmountDoc):
    payee_id: int = Field(gt=0)
    stage: Stage
    category: str = Field(min_length=2, max_length=60)
    expense_date: date


class PurchaseIn(AmountDoc):
    vendor_id: int = Field(gt=0)
    purchase_date: date
    due_date: date | None = None
    description: str = Field(default="", max_length=120)


class PaymentIn(AmountDoc):
    party_id: int = Field(gt=0)
    kind: Literal["client_receipt", "vendor_payment", "loan_repayment"]
    payment_date: date
    method: Method
    note: str = SafeText
    loan_id: int | None = Field(default=None, gt=0)


class LoanIn(Strict):
    financier_id: int = Field(gt=0)
    shipment_id: int | None = Field(default=None, gt=0)
    purpose: str = Field(default="clear shipment costs", max_length=120)
    loan_date: date
    due_date: date
    principal_usd: float = Field(gt=0, le=1e9)
    fee_pct: float = Field(default=0, ge=0, le=50)
    method: Method = "bank transfer"
    gold_backed: bool = False
    gold_price_at_start: float | None = Field(default=None, gt=0)

    @field_validator("due_date")
    @classmethod
    def _after(cls, v, info):
        ld = info.data.get("loan_date")
        if ld and v < ld:
            raise ValueError("Vade tarihi kredi tarihinden önce olamaz")
        return v
