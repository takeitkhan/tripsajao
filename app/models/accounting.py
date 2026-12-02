"""Accounting: a double-entry book kept quietly underneath plain screens.

`acct_entries` + `acct_lines` are append-only (the app database role cannot UPDATE or DELETE them): a mistake is fixed by posting a
reversing entry. Every entry must balance (a deferred constraint trigger in the migration enforces it)."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Identity, Index, Integer, Numeric, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Money, TZ, created_col, pk, tenant_fk, updated_col

_LIST = dict(nullable=False, default=list, server_default=text("'[]'::jsonb"))


class Account(Base):
    """One heading in the books. `kind` says how the system uses it (CASH, BANK, MOBILE, RECEIVABLE ...)."""
    __tablename__ = "acct_accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_acct_accounts_tenant_code"),
        CheckConstraint("type IN ('ASSET','LIABILITY','EQUITY','INCOME','EXPENSE')", name="type_valid"),
    )

    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[str] = mapped_column(String(10), nullable=False)
    kind: Mapped[Optional[str]] = mapped_column(String(24))                   # system role of the account, NULL for ones the user added
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = created_col()


class JournalEntry(Base):
    __tablename__ = "acct_entries"
    __table_args__ = (
        Index("ix_acct_entries_source", "tenant_id", "source_type", "source_id", "source_group"),
        Index("ix_acct_entries_date", "tenant_id", "entry_date"),
    )

    id: Mapped[uuid.UUID] = pk()
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True, nullable=False)
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    memo: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)      # booking | event_booking | partner_ledger | expense | refund | manual ...
    source_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    source_group: Mapped[str] = mapped_column(String(80), nullable=False, default="", server_default=text("''"))   # which part of the source (sale, pay:REF ...)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT", server_default=text("'BDT'"))
    created_by: Mapped[Optional[str]] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_col()


class JournalLine(Base):
    __tablename__ = "acct_lines"
    __table_args__ = (
        CheckConstraint("debit >= 0 AND credit >= 0 AND (debit = 0 OR credit = 0)", name="one_side"),
        Index("ix_acct_lines_account", "tenant_id", "account_id"),
    )

    id: Mapped[uuid.UUID] = pk()
    entry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("acct_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("acct_accounts.id"), nullable=False)
    debit: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0, server_default=text("0"))
    credit: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0, server_default=text("0"))
    property_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)      # which property or trip the money belongs to (for profit and loss)
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)


class Expense(Base):
    """Money the business spends: a bill or a payment, with a category and optionally the property or trip it belongs to."""
    __tablename__ = "acct_expenses"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("status IN ('POSTED','VOID')", name="status_valid"),
        Index("ix_acct_expenses_date", "tenant_id", "expense_date"),
    )

    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("acct_accounts.id"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT", server_default=text("'BDT'"))
    payee: Mapped[Optional[str]] = mapped_column(String(200))
    vendor_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    description: Mapped[Optional[str]] = mapped_column(String(300))
    property_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    paid_from_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("acct_accounts.id"))     # NULL = a bill not paid yet
    paid_on: Mapped[Optional[date]] = mapped_column(Date)
    reference: Mapped[Optional[str]] = mapped_column(String(120))
    receipt_url: Mapped[Optional[str]] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="POSTED", server_default=text("'POSTED'"))
    void_reason: Mapped[Optional[str]] = mapped_column(String(300))
    created_by: Mapped[Optional[str]] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = updated_col()


class Refund(Base):
    """What happens to money held for a cancelled booking: give it back (REFUND) or keep it as a cancellation fee (KEEP)."""
    __tablename__ = "acct_refunds"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("kind IN ('REFUND','KEEP')", name="kind_valid"),
        CheckConstraint("(booking_id IS NULL) <> (event_booking_id IS NULL)", name="one_booking"),
    )

    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    event_booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    booking_ref: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT", server_default=text("'BDT'"))
    account_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("acct_accounts.id"))      # where the refund was paid from
    refunded_on: Mapped[date] = mapped_column(Date, nullable=False)
    reference: Mapped[Optional[str]] = mapped_column(String(120))
    reason: Mapped[Optional[str]] = mapped_column(String(300))
    created_by: Mapped[Optional[str]] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_col()


class Document(Base):
    """An invoice, a payment receipt or a credit note. Numbered without gaps per business and year; never edited, only voided."""
    __tablename__ = "acct_documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "number", name="uq_acct_documents_tenant_number"),
        CheckConstraint("kind IN ('INVOICE','RECEIPT','CREDIT_NOTE')", name="kind_valid"),
        CheckConstraint("status IN ('ISSUED','VOID')", name="status_valid"),
        Index("uq_acct_documents_one_invoice", "booking_id", unique=True,
              postgresql_where=text("kind = 'INVOICE' AND status = 'ISSUED' AND booking_id IS NOT NULL")),
        Index("uq_acct_documents_one_event_invoice", "event_booking_id", unique=True,
              postgresql_where=text("kind = 'INVOICE' AND status = 'ISSUED' AND event_booking_id IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    number: Mapped[str] = mapped_column(String(24), nullable=False)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    event_booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    booking_ref: Mapped[str] = mapped_column(String(16), nullable=False)
    related_id: Mapped[Optional[uuid.UUID]] = mapped_column()              # a credit note points at the invoice it corrects
    payment_ref: Mapped[Optional[str]] = mapped_column(String(120))        # a receipt is for one payment
    refund_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BDT", server_default=text("'BDT'"))
    customer_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    lines_json: Mapped[list[Any]] = mapped_column(JSONB, **_LIST)           # [{"description", "quantity", "unit_price", "amount"}]
    subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    discount: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0, server_default=text("0"))
    vat_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0, server_default=text("0"))
    vat_amount: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0, server_default=text("0"))
    total: Mapped[Decimal] = mapped_column(Money, nullable=False, default=0)
    note: Mapped[Optional[str]] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="ISSUED", server_default=text("'ISSUED'"))
    void_reason: Mapped[Optional[str]] = mapped_column(String(300))
    created_by: Mapped[Optional[str]] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_col()


class DocCounter(Base):
    __tablename__ = "acct_counters"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True)
    prefix: Mapped[str] = mapped_column(String(6), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
