"""Accounting engine.

The books are double-entry, but nobody has to think in debits and credits: every screen speaks plain words. Money events (a booking
confirmed, a payment received, a booking cancelled, a refund, an expense, a partner's commission) are turned into balanced journal
entries by *reconciling*: for each source (say booking X, part "sale") we work out the balances the books SHOULD show now and post
only the difference. That makes every posting safe to repeat (nothing is ever counted twice), handles partial payments and
cancellations naturally, and lets `backfill` rebuild anything that was missed.

Sign convention inside this module: a target/balance is DEBIT minus CREDIT (so debit positive, credit negative)."""
import logging
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (Account, Booking, BookingStatus, ChannelLedger, ChannelSettlement, Document, EventBooking, Expense, JournalEntry, JournalLine, LedgerType,
                        PartnerLedger, Refund, Tenant)
from app.services.pricing import ZERO, q

log = logging.getLogger(__name__)

# code, name, type, kind. `kind` is how the engine finds the account; accounts the owner adds later have no kind (except money accounts).
CHART = [
    ("1010", "Cash in hand", "ASSET", "CASH"),
    ("1020", "Bank account", "ASSET", "BANK"),
    ("1030", "bKash / mobile wallet", "ASSET", "MOBILE"),
    ("1100", "Guests owe you", "ASSET", "RECEIVABLE"),
    ("1200", "Commission owed to you", "ASSET", "COMMISSION_RECV"),
    ("2010", "Partner commissions you owe", "LIABILITY", "PARTNER_PAYABLE"),
    ("2020", "Agency Partner commissions you owe", "LIABILITY", "RESELLER_PAYABLE"),
    ("2030", "Money held for cancelled bookings", "LIABILITY", "GUEST_CREDIT"),
    ("2040", "VAT to pay", "LIABILITY", "VAT_PAYABLE"),
    ("2050", "Trip Sajao fees you owe", "LIABILITY", "MARKET_PAYABLE"),
    ("2060", "Bills to pay", "LIABILITY", "BILLS_PAYABLE"),
    ("3010", "Owner's money and opening balance", "EQUITY", "EQUITY"),
    ("4010", "Room and cabin sales", "INCOME", "SALES_ROOMS"),
    ("4020", "Trip and event sales", "INCOME", "SALES_EVENTS"),
    ("4030", "Cancellation fees kept", "INCOME", "CANCEL_INCOME"),
    ("4040", "Commission earned", "INCOME", "COMMISSION_INCOME"),
    ("4090", "Other income", "INCOME", "OTHER_INCOME"),
    ("5005", "Discounts given", "EXPENSE", "DISCOUNTS"),
    ("5010", "Partner commissions", "EXPENSE", "COMM_PARTNER"),
    ("5020", "Agency Partner commissions", "EXPENSE", "COMM_RESELLER"),
    ("5030", "Trip Sajao marketplace fee", "EXPENSE", "MARKET_FEE"),
    ("5100", "Staff salaries", "EXPENSE", None),
    ("5110", "Rent", "EXPENSE", None),
    ("5120", "Electricity, water and internet", "EXPENSE", None),
    ("5130", "Fuel and transport", "EXPENSE", None),
    ("5140", "Food and supplies", "EXPENSE", None),
    ("5150", "Repairs and maintenance", "EXPENSE", None),
    ("5160", "Marketing and ads", "EXPENSE", None),
    ("5170", "Trip costs (vendors, guides, vehicles)", "EXPENSE", None),
    ("5180", "Permits and fees", "EXPENSE", None),
    ("5190", "Bank and bKash charges", "EXPENSE", None),
    ("5199", "Other expenses", "EXPENSE", None),
]
MONEY_KINDS = ("CASH", "BANK", "MOBILE")
GATEWAY_KIND = {"cash": "CASH", "bank": "BANK", "bank_transfer": "BANK", "card": "BANK", "mobile_wallet": "MOBILE", "bkash": "MOBILE", "nagad": "MOBILE",
                "rocket": "MOBILE", "upay": "MOBILE", "mfs": "MOBILE"}
# credit-side accounts show their balance the other way round (credit minus debit)
CREDIT_TYPES = ("LIABILITY", "EQUITY", "INCOME")


class Chart:
    """The business's accounts, looked up by role or id."""

    def __init__(self, accounts: list[Account]):
        self.by_id = {a.id: a for a in accounts}
        self.by_kind: dict[str, Account] = {}
        for a in sorted(accounts, key=lambda a: a.code):
            if a.kind and a.is_active and a.kind not in self.by_kind:
                self.by_kind[a.kind] = a

    def k(self, kind: str) -> Account:
        return self.by_kind[kind]

    def money(self, method: str | None) -> Account:
        """The account a payment lands in, from the payment method the staff chose."""
        kind = GATEWAY_KIND.get((method or "").strip().lower().replace(" ", "_"), "CASH")
        return self.by_kind.get(kind) or self.by_kind["CASH"]


async def ensure_chart(s: AsyncSession, tenant_id: UUID) -> Chart:
    rows = (await s.execute(select(Account).where(Account.tenant_id == tenant_id))).scalars().all()
    if not rows:
        await s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"chart:{tenant_id}"})
        for code, name, typ, kind in CHART:
            await s.execute(text("""INSERT INTO acct_accounts (id, tenant_id, code, name, type, kind, is_system, is_active, created_at)
                                    VALUES (gen_random_uuid(), :t, :c, :n, :y, :k, true, true, now()) ON CONFLICT (tenant_id, code) DO NOTHING"""),
                            {"t": tenant_id, "c": code, "n": name, "y": typ, "k": kind})
        rows = (await s.execute(select(Account).where(Account.tenant_id == tenant_id))).scalars().all()
    return Chart(list(rows))


def local_date(tenant: Tenant, dt: datetime | None) -> date:
    tz = ZoneInfo((tenant.settings_json or {}).get("timezone", "UTC")) if tenant else timezone.utc
    return (dt or datetime.now(timezone.utc)).astimezone(tz).date()


def parse_when(tenant: Tenant, value, fallback: date | None = None) -> date:
    try:
        return local_date(tenant, datetime.fromisoformat(str(value)))
    except (TypeError, ValueError):
        return fallback or local_date(tenant, None)


def vat_in(total: Decimal, percent: Decimal) -> Decimal:
    """Prices include VAT: the VAT inside a price."""
    return q(total * percent / (Decimal(100) + percent)) if percent and percent > 0 else ZERO


# ------------------------------------------------------------------------------------------ the posting engine
async def reconcile(s: AsyncSession, tenant: Tenant, source_type: str, source_id: UUID | None, group: str, targets: dict[UUID, Decimal], *,
                    on: date, memo: str, property_id: UUID | None = None, event_id: UUID | None = None, currency: str = "BDT",
                    by: str | None = None) -> bool:
    """Make the books show `targets` (account id -> debit minus credit) for this source and part. Posts only the difference."""
    if q(sum(targets.values())) != 0:
        raise ValueError(f"unbalanced targets for {source_type}:{source_id}:{group}")
    await s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"acct:{tenant.id}:{source_type}:{source_id}"})
    rows = (await s.execute(
        select(JournalLine.account_id, func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(JournalEntry.tenant_id == tenant.id, JournalEntry.source_type == source_type, JournalEntry.source_id == source_id,
               JournalEntry.source_group == group).group_by(JournalLine.account_id))).all()
    now = defaultdict(lambda: ZERO, {a: Decimal(v) for a, v in rows})
    delta = {a: q(targets.get(a, ZERO) - now[a]) for a in set(targets) | set(now)}
    delta = {a: d for a, d in delta.items() if d != 0}
    if not delta:
        return False
    entry = JournalEntry(tenant_id=tenant.id, entry_date=on, memo=memo[:300], source_type=source_type, source_id=source_id, source_group=group,
                         currency=currency, created_by=by)
    s.add(entry)
    await s.flush()
    for acct, d in delta.items():
        s.add(JournalLine(entry_id=entry.id, tenant_id=tenant.id, account_id=acct, debit=d if d > 0 else ZERO, credit=-d if d < 0 else ZERO,
                          property_id=property_id, event_id=event_id))
    await s.flush()
    return True


async def safely(s: AsyncSession, what: str, fn) -> None:
    """Accounting must never stop a booking from being taken. A failure is logged and healed by the next sync."""
    try:
        async with s.begin_nested():
            await fn()
    except Exception:  # noqa: BLE001
        log.exception("accounting could not post %s", what)


# ------------------------------------------------------------------------------------------ rooms
async def sync_booking(s: AsyncSession, tenant: Tenant, b: Booking) -> None:
    ch = await ensure_chart(s, tenant.id)
    active = b.status == BookingStatus.CONFIRMED
    total, disc = q(b.total_amount), q(b.discount_amount)
    vat = vat_in(total, Decimal(b.vat_percent or 0)) if active else ZERO
    when = local_date(tenant, b.created_at)
    dims = dict(property_id=b.property_id, currency=b.currency)
    paid = ZERO
    # 1. the sale (counted once the booking is confirmed; taken back if it is cancelled)
    sale = {ch.k("RECEIVABLE").id: total if active else ZERO, ch.k("SALES_ROOMS").id: -(total - vat + disc) if active else ZERO,
            ch.k("DISCOUNTS").id: disc if active else ZERO, ch.k("VAT_PAYABLE").id: -vat if active else ZERO}
    await reconcile(s, tenant, "booking", b.id, "sale", sale, on=when, memo=f"Booking {b.booking_ref}: sale", **dims)
    # 2. each payment received
    for p in b.payments_json or []:
        amt = q(Decimal(str(p.get("amount", 0))))
        if amt <= 0:
            continue
        paid += amt
        await reconcile(s, tenant, "booking", b.id, f"pay:{p.get('reference')}", {ch.money(p.get("gateway")).id: amt, ch.k("RECEIVABLE").id: -amt},
                        on=parse_when(tenant, p.get("at"), when), memo=f"Booking {b.booking_ref}: payment received", **dims)
    # 3. a cancelled booking: money already received is held until it is refunded or kept
    held = paid if b.status == BookingStatus.CANCELLED else ZERO
    await reconcile(s, tenant, "booking", b.id, "held", {ch.k("RECEIVABLE").id: held, ch.k("GUEST_CREDIT").id: -held}, on=local_date(tenant, b.updated_at),
                    memo=f"Booking {b.booking_ref}: cancelled, money held", **dims)
    # 4. Trip Sajao's fee on a marketplace sale
    fee = q(b.platform_fee_amount) if b.source == "MARKETPLACE" else ZERO
    await reconcile(s, tenant, "booking", b.id, "market_fee", {ch.k("MARKET_FEE").id: fee, ch.k("MARKET_PAYABLE").id: -fee}, on=local_date(tenant, b.updated_at),
                    memo=f"Booking {b.booking_ref}: Trip Sajao fee", **dims)


async def sync_event_booking(s: AsyncSession, tenant: Tenant, b: EventBooking) -> None:
    ch = await ensure_chart(s, tenant.id)
    active = b.status == "CONFIRMED"
    total = q(b.total_amount)
    vat = vat_in(total, Decimal(b.vat_percent or 0)) if active else ZERO
    when = local_date(tenant, b.created_at)
    dims = dict(event_id=b.event_id, currency=b.currency)
    await reconcile(s, tenant, "event_booking", b.id, "sale", {ch.k("RECEIVABLE").id: total if active else ZERO, ch.k("SALES_EVENTS").id: -(total - vat) if active else ZERO,
                                                                 ch.k("VAT_PAYABLE").id: -vat if active else ZERO}, on=when, memo=f"Event booking {b.booking_ref}: sale", **dims)
    paid = ZERO
    for p in b.payments_json or []:
        if p.get("status") != "VERIFIED":
            continue
        amt = q(Decimal(str(p.get("verified_amount") or p.get("amount") or 0)))
        if amt <= 0:
            continue
        paid += amt
        await reconcile(s, tenant, "event_booking", b.id, f"pay:{p.get('id')}", {ch.money(p.get("method")).id: amt, ch.k("RECEIVABLE").id: -amt},
                        on=parse_when(tenant, p.get("decided_at"), when), memo=f"Event booking {b.booking_ref}: payment received", **dims)
    held = paid if b.status in ("CANCELLED", "EXPIRED") else ZERO
    await reconcile(s, tenant, "event_booking", b.id, "held", {ch.k("RECEIVABLE").id: held, ch.k("GUEST_CREDIT").id: -held}, on=local_date(tenant, b.updated_at),
                    memo=f"Event booking {b.booking_ref}: cancelled, money held", **dims)
    fee = q(b.platform_fee_amount) if b.source == "MARKETPLACE" else ZERO
    await reconcile(s, tenant, "event_booking", b.id, "market_fee", {ch.k("MARKET_FEE").id: fee, ch.k("MARKET_PAYABLE").id: -fee}, on=local_date(tenant, b.updated_at),
                    memo=f"Event booking {b.booking_ref}: Trip Sajao fee", **dims)


# ------------------------------------------------------------------------------------------ partners
async def sync_partner_row(s: AsyncSession, tenant: Tenant, row: PartnerLedger) -> None:
    ch = await ensure_chart(s, tenant.id)
    pay, exp = ch.k("PARTNER_PAYABLE").id, ch.k("COMM_PARTNER").id
    t = row.transaction_type
    if t == LedgerType.COMMISSION:
        targets = {exp: q(row.credit), pay: -q(row.credit)}
    elif t == LedgerType.COMMISSION_REVERSAL:
        targets = {exp: -q(row.debit), pay: q(row.debit)}
    elif t == LedgerType.PAYOUT:
        targets = {pay: q(row.debit), ch.k("CASH").id: -q(row.debit)}
    else:                                    # a manual adjustment moves the balance without a cost
        amount = q(row.credit - row.debit)
        targets = {exp: amount, pay: -amount}
    prop = None
    if row.booking_id:
        prop = (await s.execute(select(Booking.property_id).where(Booking.id == row.booking_id))).scalar_one_or_none()
    await reconcile(s, tenant, "partner_ledger", row.id, "", targets, on=local_date(tenant, row.created_at), memo=row.note or f"Partner {t.value.lower()}", property_id=prop)


# ------------------------------------------------------------------------------------------ expenses
async def sync_expense(s: AsyncSession, tenant: Tenant, e: Expense) -> None:
    ch = await ensure_chart(s, tenant.id)
    live = e.status == "POSTED"
    amt = q(e.amount) if live else ZERO
    bills = ch.k("BILLS_PAYABLE").id
    dims = dict(property_id=e.property_id, event_id=e.event_id, currency=e.currency)
    label = e.description or e.payee or "Expense"
    await reconcile(s, tenant, "expense", e.id, "bill", {e.category_id: amt, bills: -amt}, on=e.expense_date, memo=label, **dims)
    paid = amt if (live and e.paid_from_id) else ZERO
    src = e.paid_from_id or ch.k("CASH").id
    await reconcile(s, tenant, "expense", e.id, "paid", {bills: paid, src: -paid}, on=e.paid_on or e.expense_date, memo=f"Paid: {label}", **dims)


# ------------------------------------------------------------------------------------------ refunds
async def sync_refund(s: AsyncSession, tenant: Tenant, r: Refund) -> None:
    ch = await ensure_chart(s, tenant.id)
    gc = ch.k("GUEST_CREDIT").id
    if r.kind == "REFUND":
        targets = {gc: q(r.amount), (r.account_id or ch.k("CASH").id): -q(r.amount)}
        memo = f"Refund to guest: {r.booking_ref}"
    else:
        targets = {gc: q(r.amount), ch.k("CANCEL_INCOME").id: -q(r.amount)}
        memo = f"Cancellation fee kept: {r.booking_ref}"
    prop = ev = None
    if r.booking_id:
        prop = (await s.execute(select(Booking.property_id).where(Booking.id == r.booking_id))).scalar_one_or_none()
    elif r.event_booking_id:
        ev = (await s.execute(select(EventBooking.event_id).where(EventBooking.id == r.event_booking_id))).scalar_one_or_none()
    await reconcile(s, tenant, "refund", r.id, "", targets, on=r.refunded_on, memo=memo, property_id=prop, event_id=ev, currency=r.currency)


async def held_for(s: AsyncSession, tenant_id: UUID, *, booking_id: UUID | None = None, event_booking_id: UUID | None = None) -> Decimal:
    """Money still held for one cancelled booking (received, minus what was refunded or kept)."""
    src, sid = ("booking", booking_id) if booking_id else ("event_booking", event_booking_id)
    ch = await ensure_chart(s, tenant_id)
    gc = ch.k("GUEST_CREDIT").id
    held = (await s.execute(select(func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0)).join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                            .where(JournalEntry.tenant_id == tenant_id, JournalEntry.source_type == src, JournalEntry.source_id == sid,
                                   JournalLine.account_id == gc))).scalar_one()
    kids = (await s.execute(select(Refund.id).where(Refund.tenant_id == tenant_id, (Refund.booking_id == booking_id) if booking_id else (Refund.event_booking_id == event_booking_id)))).scalars().all()
    taken = ZERO
    if kids:
        taken = Decimal((await s.execute(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0)).join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                         .where(JournalEntry.tenant_id == tenant_id, JournalEntry.source_type == "refund", JournalEntry.source_id.in_(kids),
                                                JournalLine.account_id == gc))).scalar_one())
    return q(Decimal(held) - taken)


# ------------------------------------------------------------------------------------------ resellers and Trip Sajao
async def sync_external(s: AsyncSession, tenant: Tenant) -> None:
    """Commission between this business and the businesses it works with. The owner books a cost and a debt to the reseller; the reseller books
    income and a claim on the owner. Rows never change once written, so only the missing ones are posted; statements are checked every time."""
    ch = await ensure_chart(s, tenant.id)
    done = {(sid, g) for sid, g in (await s.execute(select(JournalEntry.source_id, JournalEntry.source_group).where(
        JournalEntry.tenant_id == tenant.id, JournalEntry.source_type == "channel_ledger"))).all()}
    rows = (await s.execute(select(ChannelLedger).where((ChannelLedger.supplier_tenant_id == tenant.id) | (ChannelLedger.reseller_tenant_id == tenant.id))
                            .order_by(ChannelLedger.created_at))).scalars().all()
    for r in rows:
        amt = q(r.amount)
        if r.supplier_tenant_id == tenant.id and (r.id, "owner") not in done:
            prop = (await s.execute(select(Booking.property_id).where(Booking.id == r.booking_id))).scalar_one_or_none()
            await reconcile(s, tenant, "channel_ledger", r.id, "owner", {ch.k("COMM_RESELLER").id: amt, ch.k("RESELLER_PAYABLE").id: -amt}, on=r.event_date,
                            memo=f"{'Reversal of agency partner' if amt < 0 else 'Agency Partner'} commission: {r.booking_ref}", property_id=prop, currency=r.currency)
        if r.reseller_tenant_id == tenant.id and (r.id, "reseller") not in done:
            await reconcile(s, tenant, "channel_ledger", r.id, "reseller", {ch.k("COMMISSION_RECV").id: amt, ch.k("COMMISSION_INCOME").id: -amt}, on=r.event_date,
                            memo=f"{'Reversal of commission' if amt < 0 else 'Commission earned'}: {r.booking_ref}", currency=r.currency)
    for st in (await s.execute(select(ChannelSettlement).where((ChannelSettlement.supplier_tenant_id == tenant.id) | (ChannelSettlement.reseller_tenant_id == tenant.id)))).scalars():
        amt = q(st.amount)
        if st.supplier_tenant_id == tenant.id:
            paid = st.status in ("PAID", "CONFIRMED")
            await reconcile(s, tenant, "channel_statement", st.id, "owner", {ch.k("RESELLER_PAYABLE").id: amt if paid else ZERO, ch.k("CASH").id: -amt if paid else ZERO},
                            on=st.paid_on or local_date(tenant, st.paid_at), memo=f"Commission paid to {st.reseller_name}", currency=st.currency)
        if st.reseller_tenant_id == tenant.id:
            got = st.status == "CONFIRMED"
            await reconcile(s, tenant, "channel_statement", st.id, "reseller", {ch.k("CASH").id: amt if got else ZERO, ch.k("COMMISSION_RECV").id: -amt if got else ZERO},
                            on=local_date(tenant, st.confirmed_at or st.paid_at), memo=f"Commission received from {st.supplier_name}", currency=st.currency)


async def post_market_claim(s: AsyncSession, tenant: Tenant, claim_id: UUID, amount: Decimal, paid_at: datetime | None, currency: str, reference: str | None) -> None:
    """The agency paid Trip Sajao's claim for marketplace fees (called by the super admin when it marks the claim paid)."""
    ch = await ensure_chart(s, tenant.id)
    amt = q(amount)
    await reconcile(s, tenant, "market_claim", claim_id, "", {ch.k("MARKET_PAYABLE").id: amt, ch.k("CASH").id: -amt}, on=local_date(tenant, paid_at),
                    memo=f"Paid Trip Sajao marketplace fees{f' ({reference})' if reference else ''}", currency=currency)


# ------------------------------------------------------------------------------------------ cancellations and refunds
async def next_number(s: AsyncSession, tenant_id: UUID, prefix: str, on: date) -> str:
    n = (await s.execute(text("""INSERT INTO acct_counters (tenant_id, prefix, year, last) VALUES (:t, :p, :y, 1)
        ON CONFLICT (tenant_id, prefix, year) DO UPDATE SET last = acct_counters.last + 1 RETURNING last"""), {"t": tenant_id, "p": prefix, "y": on.year})).scalar_one()
    return f"{prefix}-{on.year}-{n:04d}"


async def record_refund(s: AsyncSession, tenant: Tenant, *, typ: str, b, label: str, kind: str, amount: Decimal, account_id: UUID | None, on: date,
                        reference: str | None, reason: str | None, by: str | None) -> Refund:
    """Write a refund (or a kept cancellation fee) and, for a refund, its credit note. The caller has already checked the amount."""
    ids = {"booking_id": b.id} if typ == "booking" else {"event_booking_id": b.id}
    r = Refund(tenant_id=tenant.id, booking_ref=b.booking_ref, kind=kind, amount=q(amount), currency=b.currency, account_id=account_id, refunded_on=on, reference=reference,
               reason=reason, created_by=by, **ids)
    s.add(r)
    await s.flush()
    await sync_refund(s, tenant, r)
    if kind == "REFUND":
        col = Document.booking_id if typ == "booking" else Document.event_booking_id
        inv = (await s.execute(select(Document).where(Document.tenant_id == tenant.id, Document.kind == "INVOICE", Document.status == "ISSUED", col == b.id))).scalar_one_or_none()
        c = b.customer_info_json or {}
        s.add(Document(tenant_id=tenant.id, kind="CREDIT_NOTE", number=await next_number(s, tenant.id, "CN", on), booking_ref=b.booking_ref, related_id=inv.id if inv else None,
                       refund_id=r.id, issue_date=on, currency=b.currency, customer_json={k: c.get(k) for k in ("name", "email", "phone", "address") if c.get(k)},
                       total=q(amount), subtotal=q(amount), created_by=by, note=reason,
                       lines_json=[{"description": f"Refund for cancelled booking {b.booking_ref}: {label}", "quantity": "1", "unit_price": str(q(amount)), "amount": str(q(amount))}], **ids))
        await s.flush()
    return r


async def settle_cancellation(s: AsyncSession, tenant: Tenant, b: Booking, refund: Decimal, by: str | None) -> None:
    """A cancelled booking whose refund the owner agreed: give back `refund`, keep the rest as a cancellation fee."""
    await sync_booking(s, tenant, b)
    held = await held_for(s, tenant.id, booking_id=b.id)
    refund = min(q(refund), held)
    ch = await ensure_chart(s, tenant.id)
    on = local_date(tenant, None)
    if refund > 0:
        await record_refund(s, tenant, typ="booking", b=b, label="Stay", kind="REFUND", amount=refund, account_id=ch.k("CASH").id, on=on, reference=None,
                            reason="Cancelled at the agency partner's request", by=by)
    if held - refund > 0:
        await record_refund(s, tenant, typ="booking", b=b, label="Stay", kind="KEEP", amount=held - refund, account_id=None, on=on, reference=None,
                            reason="Cancellation fee", by=by)


# ------------------------------------------------------------------------------------------ manual entries
async def post_manual(s: AsyncSession, tenant: Tenant, *, on: date, memo: str, lines: dict[UUID, Decimal], by: str | None, currency: str = "BDT",
                      group: str = "manual") -> UUID:
    sid = uuid.uuid4()
    await reconcile(s, tenant, "manual", sid, group, lines, on=on, memo=memo, currency=currency, by=by)
    return sid


# ------------------------------------------------------------------------------------------ rebuild everything
async def backfill(s: AsyncSession, tenant: Tenant) -> dict[str, int]:
    """Post anything the books are missing (older bookings, a failed posting). Safe to run any number of times."""
    await ensure_chart(s, tenant.id)
    n = {"bookings": 0, "event_bookings": 0, "partner_rows": 0, "expenses": 0, "refunds": 0}
    for b in (await s.execute(select(Booking).where(Booking.tenant_id == tenant.id))).scalars():
        await sync_booking(s, tenant, b); n["bookings"] += 1
    for e in (await s.execute(select(EventBooking).where(EventBooking.tenant_id == tenant.id))).scalars():
        await sync_event_booking(s, tenant, e); n["event_bookings"] += 1
    for r in (await s.execute(select(PartnerLedger).where(PartnerLedger.tenant_id == tenant.id).order_by(PartnerLedger.seq))).scalars():
        await sync_partner_row(s, tenant, r); n["partner_rows"] += 1
    for x in (await s.execute(select(Expense).where(Expense.tenant_id == tenant.id))).scalars():
        await sync_expense(s, tenant, x); n["expenses"] += 1
    for r in (await s.execute(select(Refund).where(Refund.tenant_id == tenant.id))).scalars():
        await sync_refund(s, tenant, r); n["refunds"] += 1
    return n


# ------------------------------------------------------------------------------------------ reading the books
async def balances(s: AsyncSession, tenant_id: UUID, *, start: date | None = None, end: date | None = None, property_id: UUID | None = None,
                   event_id: UUID | None = None) -> dict[UUID, tuple[Decimal, Decimal]]:
    """account id -> (total debit, total credit) within the dates."""
    stmt = (select(JournalLine.account_id, func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
            .join(JournalEntry, JournalEntry.id == JournalLine.entry_id).where(JournalEntry.tenant_id == tenant_id).group_by(JournalLine.account_id))
    if start:
        stmt = stmt.where(JournalEntry.entry_date >= start)
    if end:
        stmt = stmt.where(JournalEntry.entry_date <= end)
    if property_id:
        stmt = stmt.where(JournalLine.property_id == property_id)
    if event_id:
        stmt = stmt.where(JournalLine.event_id == event_id)
    return {a: (Decimal(d), Decimal(c)) for a, d, c in (await s.execute(stmt)).all()}


def natural(acct_type: str, debit: Decimal, credit: Decimal) -> Decimal:
    return q(credit - debit) if acct_type in CREDIT_TYPES else q(debit - credit)


def need(cond: bool, status: int, msg: str) -> None:
    if not cond:
        raise HTTPException(status, msg)
