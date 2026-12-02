from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import ORMModel

Money = Field(max_digits=12, decimal_places=2)


# ------------------------------------------------------------------------------------------ accounts and books
class AccountOut(ORMModel):
    id: UUID
    code: str
    name: str
    type: str
    kind: Optional[str] = None
    is_system: bool
    is_active: bool
    balance: Decimal = Decimal(0)


class AccountIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    type: Literal["ASSET", "INCOME", "EXPENSE"] = "EXPENSE"
    kind: Optional[Literal["CASH", "BANK", "MOBILE"]] = Field(default=None, description="Set for another money account, for example a second bank or a bKash number")

    @model_validator(mode="after")
    def _kind(self):
        if self.kind and self.type != "ASSET":
            raise ValueError("only money accounts have a kind")
        if self.type == "ASSET" and not self.kind:
            raise ValueError("choose cash, bank or mobile wallet for a money account")
        self.name = self.name.strip()
        return self


class AccountPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    is_active: Optional[bool] = None


class MoneyBalance(BaseModel):
    id: UUID
    name: str
    kind: str
    balance: Decimal


class Summary(BaseModel):
    currency: str
    start: date
    end: date
    money: list[MoneyBalance]
    cash_total: Decimal
    guests_owe: Decimal
    you_owe: Decimal
    owe_partners: Decimal
    owe_resellers: Decimal
    owe_bills: Decimal
    owe_vat: Decimal
    owe_market: Decimal
    held_for_guests: Decimal
    income: Decimal
    expenses: Decimal
    profit: Decimal
    sales_by_day: list[dict]


class PLRow(BaseModel):
    account_id: UUID
    code: str
    name: str
    amount: Decimal


class PropertyPL(BaseModel):
    key: str
    name: str
    kind: str
    income: Decimal
    expenses: Decimal
    profit: Decimal


class ProfitLoss(BaseModel):
    start: date
    end: date
    income: list[PLRow]
    expenses: list[PLRow]
    total_income: Decimal
    total_expenses: Decimal
    profit: Decimal
    margin_percent: Optional[Decimal] = None
    by_place: list[PropertyPL] = []


class StatementLine(BaseModel):
    date: date
    memo: str
    source_type: str
    source_id: Optional[UUID] = None
    debit: Decimal
    credit: Decimal
    balance: Decimal


class Statement(BaseModel):
    account: AccountOut
    opening: Decimal
    closing: Decimal
    lines: list[StatementLine]


class OwedRow(BaseModel):
    kind: str
    id: UUID
    ref: str
    name: str
    where: str
    date: date
    total: Decimal
    paid: Decimal
    due: Decimal
    days: int


class Receivables(BaseModel):
    total: Decimal
    rows: list[OwedRow]


class PayableRow(BaseModel):
    kind: str
    name: str
    amount: Decimal
    note: Optional[str] = None
    id: Optional[UUID] = None
    booking_type: Optional[str] = Field(default=None, description="For money held: booking or event_booking")


class Payables(BaseModel):
    total: Decimal
    rows: list[PayableRow]


class VatRow(BaseModel):
    month: str
    sales_excluding_vat: Decimal
    vat: Decimal


class VatReport(BaseModel):
    vat_percent: Decimal
    bin: Optional[str] = None
    total_vat: Decimal
    rows: list[VatRow]


class TrialRow(BaseModel):
    code: str
    name: str
    type: str
    debit: Decimal
    credit: Decimal


class TrialBalance(BaseModel):
    rows: list[TrialRow]
    total_debit: Decimal
    total_credit: Decimal
    balanced: bool


class JournalLineOut(BaseModel):
    account: str
    debit: Decimal
    credit: Decimal


class JournalOut(BaseModel):
    id: UUID
    seq: int
    date: date
    memo: str
    source_type: str
    created_by: Optional[str] = None
    lines: list[JournalLineOut]


class SettingsOut(BaseModel):
    vat_percent: Decimal
    bin: Optional[str] = None
    invoice_note: Optional[str] = None
    currency: str


class SettingsIn(BaseModel):
    vat_percent: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2, default=0)
    invoice_note: Optional[str] = Field(default=None, max_length=500)


class TransferIn(BaseModel):
    from_id: UUID
    to_id: UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    on: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _differ(self):
        if self.from_id == self.to_id:
            raise ValueError("choose two different accounts")
        return self


class OpeningIn(BaseModel):
    account_id: UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    on: Optional[date] = None


class OtherIncomeIn(BaseModel):
    account_id: UUID = Field(description="The cash, bank or wallet account that received the money")
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    on: Optional[date] = None
    note: str = Field(min_length=2, max_length=200)


class SyncOut(BaseModel):
    bookings: int
    event_bookings: int
    partner_rows: int
    expenses: int
    refunds: int


# ------------------------------------------------------------------------------------------ expenses
class ExpenseIn(BaseModel):
    expense_date: Optional[date] = None
    category_id: UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    payee: Optional[str] = Field(default=None, max_length=200)
    vendor_id: Optional[UUID] = None
    description: Optional[str] = Field(default=None, max_length=300)
    property_id: Optional[UUID] = None
    event_id: Optional[UUID] = None
    paid_from_id: Optional[UUID] = Field(default=None, description="The cash, bank or wallet account it was paid from. Leave empty for a bill not paid yet")
    reference: Optional[str] = Field(default=None, max_length=120)
    receipt_url: Optional[str] = Field(default=None, max_length=500)

    model_config = ConfigDict(json_schema_extra={"example": {
        "category_id": "00000000-0000-0000-0000-000000000000", "amount": "4500.00", "payee": "Hasan Transport", "description": "Microbus to Sajek",
        "event_id": "00000000-0000-0000-0000-000000000000", "paid_from_id": "00000000-0000-0000-0000-000000000000"}})


class ExpensePatch(BaseModel):
    expense_date: Optional[date] = None
    category_id: Optional[UUID] = None
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    payee: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=300)
    property_id: Optional[UUID] = None
    event_id: Optional[UUID] = None
    reference: Optional[str] = Field(default=None, max_length=120)
    receipt_url: Optional[str] = Field(default=None, max_length=500)


class ExpensePay(BaseModel):
    paid_from_id: UUID
    paid_on: Optional[date] = None
    reference: Optional[str] = Field(default=None, max_length=120)


class VoidIn(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


class ExpenseOut(ORMModel):
    id: UUID
    expense_date: date
    category_id: UUID
    category: str = ""
    amount: Decimal
    currency: str
    payee: Optional[str] = None
    vendor_id: Optional[UUID] = None
    description: Optional[str] = None
    property_id: Optional[UUID] = None
    property_name: Optional[str] = None
    event_id: Optional[UUID] = None
    event_title: Optional[str] = None
    paid_from_id: Optional[UUID] = None
    paid_from: Optional[str] = None
    paid_on: Optional[date] = None
    reference: Optional[str] = None
    receipt_url: Optional[str] = None
    status: str
    paid: bool = False
    void_reason: Optional[str] = None
    created_at: datetime


class ExpenseTotals(BaseModel):
    total: Decimal
    unpaid: Decimal
    by_category: list[dict]


# ------------------------------------------------------------------------------------------ invoices and refunds
class DocLine(BaseModel):
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal


class DocumentOut(ORMModel):
    id: UUID
    kind: str
    number: str
    booking_id: Optional[UUID] = None
    event_booking_id: Optional[UUID] = None
    booking_ref: str
    related_id: Optional[UUID] = None
    payment_ref: Optional[str] = None
    refund_id: Optional[UUID] = None
    issue_date: date
    due_date: Optional[date] = None
    currency: str
    customer: dict = Field(default_factory=dict, validation_alias="customer_json")
    lines: list[dict] = Field(default_factory=list, validation_alias="lines_json")
    subtotal: Decimal
    discount: Decimal
    vat_percent: Decimal
    vat_amount: Decimal
    total: Decimal
    note: Optional[str] = None
    status: str
    void_reason: Optional[str] = None
    created_at: datetime


class DocumentFull(DocumentOut):
    business: dict = {}
    paid_amount: Decimal = Decimal(0)
    balance_due: Decimal = Decimal(0)
    related_number: Optional[str] = None


class IssueInvoice(BaseModel):
    booking_id: Optional[UUID] = None
    event_booking_id: Optional[UUID] = None
    due_date: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _one(self):
        if (self.booking_id is None) == (self.event_booking_id is None):
            raise ValueError("give either booking_id or event_booking_id")
        return self


class IssueReceipt(BaseModel):
    booking_id: Optional[UUID] = None
    event_booking_id: Optional[UUID] = None
    payment_ref: str = Field(min_length=1, max_length=120, description="The reference (rooms) or id (events) of the payment")

    @model_validator(mode="after")
    def _one(self):
        if (self.booking_id is None) == (self.event_booking_id is None):
            raise ValueError("give either booking_id or event_booking_id")
        return self


class RefundIn(BaseModel):
    booking_id: Optional[UUID] = None
    event_booking_id: Optional[UUID] = None
    kind: Literal["REFUND", "KEEP"] = Field(description="REFUND gives money back to the guest; KEEP keeps it as a cancellation fee")
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    account_id: Optional[UUID] = Field(default=None, description="For a refund: the cash, bank or wallet account it is paid from")
    refunded_on: Optional[date] = None
    reference: Optional[str] = Field(default=None, max_length=120)
    reason: Optional[str] = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _one(self):
        if (self.booking_id is None) == (self.event_booking_id is None):
            raise ValueError("give either booking_id or event_booking_id")
        return self


class RefundOut(ORMModel):
    id: UUID
    booking_id: Optional[UUID] = None
    event_booking_id: Optional[UUID] = None
    booking_ref: str
    kind: str
    amount: Decimal
    currency: str
    account_id: Optional[UUID] = None
    account: Optional[str] = None
    refunded_on: date
    reference: Optional[str] = None
    reason: Optional[str] = None
    credit_note_number: Optional[str] = None
    created_at: datetime


class BookingMoney(BaseModel):
    type: Literal["booking", "event_booking"]
    id: UUID
    ref: str
    status: str
    currency: str
    total: Decimal
    paid: Decimal
    balance_due: Decimal
    held: Decimal
    can_refund: bool
    invoice: Optional[DocumentOut] = None
    payments: list[dict]
    receipts: list[DocumentOut]
    credit_notes: list[DocumentOut]
    refunds: list[RefundOut]
