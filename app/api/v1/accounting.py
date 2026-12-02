"""Accounts and reports in plain words: where the money is, who owes whom, what was earned and spent."""
import csv
import io
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select

from app.core.deps import TenantContext, authorize
from app.models import Account, Booking, BookingStatus, EventBooking, Expense, JournalEntry, JournalLine, Partner, PartnerLedger, Property, Refund, TourEvent, Unit
from app.schemas.accounting import (AccountIn, AccountOut, AccountPatch, JournalLineOut, JournalOut, MoneyBalance, OpeningIn, OtherIncomeIn, OwedRow, PayableRow, Payables,
                                    PLRow, ProfitLoss, PropertyPL, Receivables, SettingsIn, SettingsOut, Statement, StatementLine, Summary, SyncOut, TransferIn,
                                    TrialBalance, TrialRow, VatReport, VatRow)
from app.services import accounting as acct
from app.services.crm import _safe
from app.services.pricing import ZERO, q

router = APIRouter(prefix="/accounting", tags=["accounting"])
READ, WRITE = "accounting:read", "accounting:write"


def _today(ctx: TenantContext) -> date:
    return acct.local_date(ctx.tenant, None)


def _period(ctx: TenantContext, start: date | None, end: date | None) -> tuple[date, date]:
    t = _today(ctx)
    start = start or t.replace(day=1)
    end = end or t
    if end < start:
        raise HTTPException(422, "The end date is before the start date")
    return start, end


def _cur(ctx: TenantContext) -> str:
    return (ctx.tenant.settings_json or {}).get("currency") or "BDT"


async def _chart(ctx: TenantContext) -> acct.Chart:
    return await acct.ensure_chart(ctx.session, ctx.tenant.id)


def _who(ctx: TenantContext) -> str:
    return str(ctx.principal.user_id or ctx.principal.kind)


async def _fresh(ctx: TenantContext) -> None:
    """Bring in commission between businesses before reading (only what is missing is posted)."""
    await acct.ensure_chart(ctx.session, ctx.tenant.id)
    await acct.safely(ctx.session, "agency partner commission", lambda: acct.sync_external(ctx.session, ctx.tenant))


# ------------------------------------------------------------------------------------------ the picture
@router.get("/summary", response_model=Summary, summary="Money in hand, who owes whom, and what was earned and spent in a period")
async def summary(start: date | None = None, end: date | None = None, ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    start, end = _period(ctx, start, end)
    ch = await _chart(ctx)
    bal = await acct.balances(ctx.session, ctx.tenant.id)
    per = await acct.balances(ctx.session, ctx.tenant.id, start=start, end=end)

    def now(kind: str) -> Decimal:
        a = ch.k(kind)
        d, c = bal.get(a.id, (ZERO, ZERO))
        return acct.natural(a.type, d, c)

    money = []
    for a in sorted(ch.by_id.values(), key=lambda a: a.code):
        if a.type == "ASSET" and a.kind in acct.MONEY_KINDS and a.is_active:
            d, c = bal.get(a.id, (ZERO, ZERO))
            money.append(MoneyBalance(id=a.id, name=a.name, kind=a.kind, balance=acct.natural(a.type, d, c)))
    income = sum((acct.natural(a.type, *per.get(a.id, (ZERO, ZERO))) for a in ch.by_id.values() if a.type == "INCOME"), ZERO)
    spent = sum((acct.natural(a.type, *per.get(a.id, (ZERO, ZERO))) for a in ch.by_id.values() if a.type == "EXPENSE"), ZERO)
    days = (await ctx.session.execute(
        select(JournalEntry.entry_date, func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id).join(Account, Account.id == JournalLine.account_id)
        .where(JournalEntry.tenant_id == ctx.tenant.id, Account.type == "INCOME", JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
        .group_by(JournalEntry.entry_date).order_by(JournalEntry.entry_date))).all()
    owe = dict(partners=now("PARTNER_PAYABLE"), resellers=now("RESELLER_PAYABLE"), bills=now("BILLS_PAYABLE"), vat=now("VAT_PAYABLE"), market=now("MARKET_PAYABLE"), held=now("GUEST_CREDIT"))
    return Summary(currency=_cur(ctx), start=start, end=end, money=money, cash_total=q(sum((m.balance for m in money), ZERO)), guests_owe=now("RECEIVABLE"),
                   you_owe=q(sum(owe.values(), ZERO)), owe_partners=owe["partners"], owe_resellers=owe["resellers"], owe_bills=owe["bills"], owe_vat=owe["vat"],
                   owe_market=owe["market"], held_for_guests=owe["held"], income=q(income), expenses=q(spent), profit=q(income - spent),
                   sales_by_day=[{"date": d.isoformat(), "amount": str(q(Decimal(v)))} for d, v in days])


async def _places(ctx: TenantContext) -> dict[str, tuple[str, str]]:
    out = {}
    for pid, name in (await ctx.session.execute(select(Property.id, Property.name).where(Property.tenant_id == ctx.tenant.id))).all():
        out[f"p:{pid}"] = (name, "property")
    for eid, title in (await ctx.session.execute(select(TourEvent.id, TourEvent.title).where(TourEvent.tenant_id == ctx.tenant.id))).all():
        out[f"e:{eid}"] = (title, "event")
    return out


@router.get("/profit-loss", response_model=ProfitLoss, summary="Profit and loss for a period, optionally for one property or trip")
async def profit_loss(start: date | None = None, end: date | None = None, property_id: UUID | None = None, event_id: UUID | None = None,
                      ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    start, end = _period(ctx, start, end)
    ch = await _chart(ctx)
    per = await acct.balances(ctx.session, ctx.tenant.id, start=start, end=end, property_id=property_id, event_id=event_id)
    inc, exp = [], []
    for a in sorted(ch.by_id.values(), key=lambda a: a.code):
        if a.type not in ("INCOME", "EXPENSE"):
            continue
        amt = acct.natural(a.type, *per.get(a.id, (ZERO, ZERO)))
        if amt != 0:
            (inc if a.type == "INCOME" else exp).append(PLRow(account_id=a.id, code=a.code, name=a.name, amount=amt))
    ti, te = q(sum((r.amount for r in inc), ZERO)), q(sum((r.amount for r in exp), ZERO))
    by_place: list[PropertyPL] = []
    if not property_id and not event_id:
        rows = (await ctx.session.execute(
            select(JournalLine.property_id, JournalLine.event_id, Account.type, func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
            .join(JournalEntry, JournalEntry.id == JournalLine.entry_id).join(Account, Account.id == JournalLine.account_id)
            .where(JournalEntry.tenant_id == ctx.tenant.id, Account.type.in_(["INCOME", "EXPENSE"]), JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
            .group_by(JournalLine.property_id, JournalLine.event_id, Account.type))).all()
        names, agg = await _places(ctx), defaultdict(lambda: [ZERO, ZERO])
        for pid, eid, typ, d, c in rows:
            key = f"p:{pid}" if pid else f"e:{eid}" if eid else "other"
            agg[key][0 if typ == "INCOME" else 1] += acct.natural(typ, Decimal(d), Decimal(c))
        for key, (i, e) in agg.items():
            name, kind = names.get(key, ("Not linked to a property or trip", "other"))
            by_place.append(PropertyPL(key=key, name=name, kind=kind, income=q(i), expenses=q(e), profit=q(i - e)))
        by_place.sort(key=lambda r: -r.profit)
    return ProfitLoss(start=start, end=end, income=inc, expenses=exp, total_income=ti, total_expenses=te, profit=q(ti - te),
                      margin_percent=q(100 * (ti - te) / ti) if ti > 0 else None, by_place=by_place)


@router.get("/accounts", response_model=list[AccountOut], summary="Every account with its balance now")
async def accounts(ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    ch = await _chart(ctx)
    bal = await acct.balances(ctx.session, ctx.tenant.id)
    return [AccountOut(id=a.id, code=a.code, name=a.name, type=a.type, kind=a.kind, is_system=a.is_system, is_active=a.is_active,
                       balance=acct.natural(a.type, *bal.get(a.id, (ZERO, ZERO)))) for a in sorted(ch.by_id.values(), key=lambda a: a.code)]


@router.post("/accounts", response_model=AccountOut, status_code=201, summary="Add a money account (another bank, a bKash number) or an expense or income heading")
async def add_account(body: AccountIn, ctx: TenantContext = Depends(authorize(WRITE))):
    ch = await _chart(ctx)
    base = {"ASSET": 1040, "INCOME": 4100, "EXPENSE": 5200}[body.type]
    taken = {a.code for a in ch.by_id.values()}
    code = next(str(c) for c in range(base, base + 800) if str(c) not in taken)
    if any(a.name.lower() == body.name.lower() and a.type == body.type for a in ch.by_id.values()):
        raise HTTPException(409, "There is already an account with this name")
    a = Account(tenant_id=ctx.tenant.id, code=code, name=body.name, type=body.type, kind=body.kind, is_system=False)
    ctx.session.add(a)
    await ctx.session.flush()
    return AccountOut(id=a.id, code=a.code, name=a.name, type=a.type, kind=a.kind, is_system=False, is_active=True)


@router.patch("/accounts/{account_id}", response_model=AccountOut, summary="Rename an account or hide one you added (built-in accounts can only be renamed)")
async def patch_account(account_id: UUID, body: AccountPatch, ctx: TenantContext = Depends(authorize(WRITE))):
    a = await ctx.session.get(Account, account_id)
    if a is None or a.tenant_id != ctx.tenant.id:
        raise HTTPException(404, "Account not found")
    if body.name:
        a.name = body.name.strip()
    if body.is_active is not None:
        if a.is_system and not body.is_active:
            raise HTTPException(409, "A built-in account cannot be hidden")
        a.is_active = body.is_active
    await ctx.session.flush()
    bal = await acct.balances(ctx.session, ctx.tenant.id)
    return AccountOut(id=a.id, code=a.code, name=a.name, type=a.type, kind=a.kind, is_system=a.is_system, is_active=a.is_active, balance=acct.natural(a.type, *bal.get(a.id, (ZERO, ZERO))))


@router.get("/accounts/{account_id}/statement", response_model=Statement, summary="One account like a bank statement: every line with a running balance")
async def statement(account_id: UUID, start: date | None = None, end: date | None = None, ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    start, end = _period(ctx, start, end)
    a = await ctx.session.get(Account, account_id)
    if a is None or a.tenant_id != ctx.tenant.id:
        raise HTTPException(404, "Account not found")
    before = (await ctx.session.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                                         .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                         .where(JournalEntry.tenant_id == ctx.tenant.id, JournalLine.account_id == a.id, JournalEntry.entry_date < start))).one()
    opening = acct.natural(a.type, Decimal(before[0]), Decimal(before[1]))
    rows = (await ctx.session.execute(select(JournalEntry, JournalLine).join(JournalLine, JournalLine.entry_id == JournalEntry.id)
                                      .where(JournalEntry.tenant_id == ctx.tenant.id, JournalLine.account_id == a.id, JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
                                      .order_by(JournalEntry.entry_date, JournalEntry.seq))).all()
    run, lines = opening, []
    sign = 1 if a.type not in acct.CREDIT_TYPES else -1
    for e, l in rows:
        run = q(run + sign * (l.debit - l.credit))
        lines.append(StatementLine(date=e.entry_date, memo=e.memo, source_type=e.source_type, source_id=e.source_id, debit=l.debit, credit=l.credit, balance=run))
    bal = await acct.balances(ctx.session, ctx.tenant.id)
    return Statement(account=AccountOut(id=a.id, code=a.code, name=a.name, type=a.type, kind=a.kind, is_system=a.is_system, is_active=a.is_active,
                                        balance=acct.natural(a.type, *bal.get(a.id, (ZERO, ZERO)))), opening=opening, closing=run, lines=lines)


# ------------------------------------------------------------------------------------------ who owes whom
@router.get("/receivables", response_model=Receivables, summary="Confirmed bookings where the guest still owes money")
async def receivables(ctx: TenantContext = Depends(authorize(READ))):
    today, rows = _today(ctx), []
    rooms = (await ctx.session.execute(
        select(Booking, Property.name, Unit.unit_name).join(Property, Property.id == Booking.property_id).join(Unit, Unit.id == Booking.unit_id)
        .where(Booking.tenant_id == ctx.tenant.id, Booking.status == BookingStatus.CONFIRMED, Booking.total_amount > Booking.paid_amount).order_by(Booking.check_in))).all()
    for b, prop, unit in rooms:
        rows.append(OwedRow(kind="booking", id=b.id, ref=b.booking_ref, name=(b.customer_info_json or {}).get("name", ""), where=f"{prop} / {unit}", date=b.check_in,
                            total=b.total_amount, paid=b.paid_amount, due=q(b.total_amount - b.paid_amount), days=max((today - acct.local_date(ctx.tenant, b.created_at)).days, 0)))
    events = (await ctx.session.execute(
        select(EventBooking, TourEvent.title, TourEvent.starts_on).join(TourEvent, TourEvent.id == EventBooking.event_id)
        .where(EventBooking.tenant_id == ctx.tenant.id, EventBooking.status == "CONFIRMED", EventBooking.total_amount > EventBooking.paid_amount).order_by(TourEvent.starts_on))).all()
    for b, title, starts in events:
        rows.append(OwedRow(kind="event_booking", id=b.id, ref=b.booking_ref, name=(b.customer_info_json or {}).get("name", ""), where=title, date=starts, total=b.total_amount,
                            paid=b.paid_amount, due=q(b.total_amount - b.paid_amount), days=max((today - acct.local_date(ctx.tenant, b.created_at)).days, 0)))
    return Receivables(total=q(sum((r.due for r in rows), ZERO)), rows=rows)


@router.get("/payables", response_model=Payables, summary="Everything the business owes: partners, bills, VAT, money held for cancelled bookings")
async def payables(ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    ch = await _chart(ctx)
    out: list[PayableRow] = []
    partners = (await ctx.session.execute(
        select(Partner.id, Partner.name, func.coalesce(func.sum(PartnerLedger.credit - PartnerLedger.debit), 0))
        .join(PartnerLedger, PartnerLedger.partner_id == Partner.id).where(Partner.tenant_id == ctx.tenant.id).group_by(Partner.id, Partner.name))).all()
    out += [PayableRow(kind="partner", id=i, name=n, amount=q(Decimal(v)), note="Commission not paid out yet") for i, n, v in partners if Decimal(v) > 0]
    bills = (await ctx.session.execute(select(Expense).where(Expense.tenant_id == ctx.tenant.id, Expense.status == "POSTED", Expense.paid_from_id.is_(None))
                                       .order_by(Expense.expense_date))).scalars().all()
    out += [PayableRow(kind="bill", id=e.id, name=e.payee or e.description or "Bill", amount=q(e.amount), note=e.description) for e in bills]
    bal = await acct.balances(ctx.session, ctx.tenant.id)
    for kind, label, note in (("VAT_PAYABLE", "VAT collected", "To pay to the tax office"), ("RESELLER_PAYABLE", "Agency Partners", "Commission on bookings they sold"),
                              ("MARKET_PAYABLE", "Trip Sajao marketplace fees", "Fee on bookings guests made on tripsajao.com")):
        a = ch.k(kind)
        v = acct.natural(a.type, *bal.get(a.id, (ZERO, ZERO)))
        if v > 0:
            out.append(PayableRow(kind=kind.lower(), name=label, amount=v, note=note))
    # money held for cancelled bookings: received, not yet refunded or kept
    held = (await ctx.session.execute(
        select(JournalEntry.source_type, JournalEntry.source_id, func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .where(JournalEntry.tenant_id == ctx.tenant.id, JournalLine.account_id == ch.k("GUEST_CREDIT").id, JournalEntry.source_type.in_(["booking", "event_booking"]))
        .group_by(JournalEntry.source_type, JournalEntry.source_id))).all()
    for typ, sid, v in held:
        left = await acct.held_for(ctx.session, ctx.tenant.id, **({"booking_id": sid} if typ == "booking" else {"event_booking_id": sid}))
        if left > 0:
            b = await ctx.session.get(Booking if typ == "booking" else EventBooking, sid)
            out.append(PayableRow(kind="held", id=sid, booking_type=typ, name=f"{b.booking_ref} ({(b.customer_info_json or {}).get('name', '')})", amount=left, note="Cancelled: refund it or keep it as a fee"))
    return Payables(total=q(sum((r.amount for r in out), ZERO)), rows=out)


@router.get("/vat", response_model=VatReport, summary="VAT collected, month by month")
async def vat(start: date | None = None, end: date | None = None, ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    t = _today(ctx)
    start, end = start or t.replace(month=1, day=1), end or t
    ch = await _chart(ctx)
    month = func.to_char(JournalEntry.entry_date, "YYYY-MM")
    months = (await ctx.session.execute(
        select(month, func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .where(JournalEntry.tenant_id == ctx.tenant.id, JournalLine.account_id == ch.k("VAT_PAYABLE").id, JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
        .group_by(month).order_by(month))).all()
    sales = dict((await ctx.session.execute(
        select(month, func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id).join(Account, Account.id == JournalLine.account_id)
        .where(JournalEntry.tenant_id == ctx.tenant.id, Account.kind.in_(["SALES_ROOMS", "SALES_EVENTS"]), JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
        .group_by(month))).all())
    st = ctx.tenant.settings_json or {}
    return VatReport(vat_percent=Decimal(str(st.get("vat_percent") or 0)), bin=(st.get("business") or {}).get("bin"), total_vat=q(sum((Decimal(v) for _, v in months), ZERO)),
                     rows=[VatRow(month=m, sales_excluding_vat=q(Decimal(sales.get(m, 0))), vat=q(Decimal(v))) for m, v in months])


@router.get("/trial-balance", response_model=TrialBalance, summary="Every account's totals; the two sides must always match")
async def trial_balance(ctx: TenantContext = Depends(authorize(READ))):
    await _fresh(ctx)
    ch = await _chart(ctx)
    bal = await acct.balances(ctx.session, ctx.tenant.id)
    rows = [TrialRow(code=a.code, name=a.name, type=a.type, debit=q(bal[a.id][0]), credit=q(bal[a.id][1])) for a in sorted(ch.by_id.values(), key=lambda a: a.code) if a.id in bal]
    td, tc = q(sum((r.debit for r in rows), ZERO)), q(sum((r.credit for r in rows), ZERO))
    return TrialBalance(rows=rows, total_debit=td, total_credit=tc, balanced=td == tc)


@router.get("/journal", response_model=list[JournalOut], summary="The full record of every posting, newest first")
async def journal(start: date | None = None, end: date | None = None, q_: str | None = Query(None, alias="q", max_length=80), limit: int = Query(50, ge=1, le=200),
                  offset: int = Query(0, ge=0), ctx: TenantContext = Depends(authorize(READ))):
    stmt = select(JournalEntry).where(JournalEntry.tenant_id == ctx.tenant.id).order_by(JournalEntry.entry_date.desc(), JournalEntry.seq.desc()).limit(limit).offset(offset)
    if start:
        stmt = stmt.where(JournalEntry.entry_date >= start)
    if end:
        stmt = stmt.where(JournalEntry.entry_date <= end)
    if q_:
        stmt = stmt.where(JournalEntry.memo.ilike(f"%{q_.strip()}%"))
    entries = (await ctx.session.execute(stmt)).scalars().all()
    ch = await _chart(ctx)
    lines = defaultdict(list)
    if entries:
        for l in (await ctx.session.execute(select(JournalLine).where(JournalLine.entry_id.in_([e.id for e in entries])))).scalars():
            lines[l.entry_id].append(JournalLineOut(account=ch.by_id[l.account_id].name, debit=l.debit, credit=l.credit))
    return [JournalOut(id=e.id, seq=e.seq, date=e.entry_date, memo=e.memo, source_type=e.source_type, created_by=e.created_by, lines=lines[e.id]) for e in entries]


# ------------------------------------------------------------------------------------------ recording money by hand
def _money_account(ch: acct.Chart, account_id: UUID) -> Account:
    a = ch.by_id.get(account_id)
    if a is None or a.type != "ASSET" or a.kind not in acct.MONEY_KINDS or not a.is_active:
        raise HTTPException(422, "Choose a cash, bank or wallet account")
    return a


@router.post("/transfers", status_code=201, summary="Move money between your own accounts (cash to bank, bank to bKash ...)")
async def transfer(body: TransferIn, ctx: TenantContext = Depends(authorize(WRITE))):
    ch = await _chart(ctx)
    a, b = _money_account(ch, body.from_id), _money_account(ch, body.to_id)
    amt = q(body.amount)
    await acct.post_manual(ctx.session, ctx.tenant, on=body.on or _today(ctx), memo=body.note or f"Moved money: {a.name} to {b.name}", lines={a.id: -amt, b.id: amt}, by=_who(ctx), currency=_cur(ctx), group="transfer")
    return {"detail": "Done"}


@router.post("/opening-balance", status_code=201, summary="Enter the money you already had in an account when you started using Trip Sajao")
async def opening(body: OpeningIn, ctx: TenantContext = Depends(authorize(WRITE))):
    ch = await _chart(ctx)
    a = _money_account(ch, body.account_id)
    amt = q(body.amount)
    await acct.post_manual(ctx.session, ctx.tenant, on=body.on or _today(ctx), memo=f"Opening balance: {a.name}", lines={a.id: amt, ch.k("EQUITY").id: -amt}, by=_who(ctx), currency=_cur(ctx), group="opening")
    return {"detail": "Done"}


@router.post("/other-income", status_code=201, summary="Record money received that is not a booking (a sponsorship, a deposit returned ...)")
async def other_income(body: OtherIncomeIn, ctx: TenantContext = Depends(authorize(WRITE))):
    ch = await _chart(ctx)
    a = _money_account(ch, body.account_id)
    amt = q(body.amount)
    await acct.post_manual(ctx.session, ctx.tenant, on=body.on or _today(ctx), memo=body.note, lines={a.id: amt, ch.k("OTHER_INCOME").id: -amt}, by=_who(ctx), currency=_cur(ctx), group="income")
    return {"detail": "Done"}


@router.post("/sync", response_model=SyncOut, summary="Bring the books up to date with every booking, payment, commission and expense (safe to run any time)")
async def sync(ctx: TenantContext = Depends(authorize(WRITE))):
    return SyncOut(**await acct.backfill(ctx.session, ctx.tenant))


@router.get("/settings", response_model=SettingsOut, summary="VAT rate and the note printed on invoices")
async def get_settings(ctx: TenantContext = Depends(authorize(READ))):
    st = ctx.tenant.settings_json or {}
    return SettingsOut(vat_percent=Decimal(str(st.get("vat_percent") or 0)), bin=(st.get("business") or {}).get("bin"), invoice_note=st.get("invoice_note"), currency=_cur(ctx))


@router.put("/settings", response_model=SettingsOut, summary="Set the VAT rate (prices include VAT; it applies to bookings made from now on) and the invoice note")
async def put_settings(body: SettingsIn, ctx: TenantContext = Depends(authorize(WRITE))):
    st = dict(ctx.tenant.settings_json or {})
    st["vat_percent"] = float(body.vat_percent)
    st["invoice_note"] = (body.invoice_note or "").strip() or None
    ctx.tenant.settings_json = st
    await ctx.session.flush()
    return await get_settings(ctx)


# ------------------------------------------------------------------------------------------ downloads for Excel
def _csv(rows: list[list], header: list[str], name: str) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([_safe(c) if isinstance(c, str) else c for c in r])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@router.get("/export/journal", summary="Download every posting in the period as a CSV file (opens in Excel)")
async def export_journal(start: date | None = None, end: date | None = None, ctx: TenantContext = Depends(authorize(READ))):
    start, end = _period(ctx, start, end)
    ch = await _chart(ctx)
    rows = (await ctx.session.execute(select(JournalEntry, JournalLine).join(JournalLine, JournalLine.entry_id == JournalEntry.id)
                                      .where(JournalEntry.tenant_id == ctx.tenant.id, JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
                                      .order_by(JournalEntry.entry_date, JournalEntry.seq).limit(100000))).all()
    return _csv([[e.entry_date.isoformat(), e.seq, e.memo, ch.by_id[l.account_id].code, ch.by_id[l.account_id].name, f"{l.debit:.2f}", f"{l.credit:.2f}"] for e, l in rows],
                ["Date", "Entry", "What happened", "Account code", "Account", "Debit", "Credit"], f"journal-{start}-{end}.csv")


@router.get("/export/profit-loss", summary="Download profit and loss as a CSV file (opens in Excel)")
async def export_pl(start: date | None = None, end: date | None = None, property_id: UUID | None = None, event_id: UUID | None = None,
                    ctx: TenantContext = Depends(authorize(READ))):
    pl = await profit_loss(start, end, property_id, event_id, ctx)
    rows = [["Income", r.code, r.name, f"{r.amount:.2f}"] for r in pl.income] + [["Total income", "", "", f"{pl.total_income:.2f}"]]
    rows += [["Expense", r.code, r.name, f"{r.amount:.2f}"] for r in pl.expenses] + [["Total expenses", "", "", f"{pl.total_expenses:.2f}"], ["Profit", "", "", f"{pl.profit:.2f}"]]
    return _csv(rows, ["Section", "Code", "Account", "Amount"], f"profit-loss-{pl.start}-{pl.end}.csv")


@router.get("/export/receivables", summary="Download who owes you money as a CSV file (opens in Excel)")
async def export_receivables(ctx: TenantContext = Depends(authorize(READ))):
    r = await receivables(ctx)
    return _csv([[x.ref, x.name, x.where, x.date.isoformat(), f"{x.total:.2f}", f"{x.paid:.2f}", f"{x.due:.2f}", x.days] for x in r.rows],
                ["Booking", "Guest", "Where", "Date", "Total", "Paid", "Still owed", "Days since booked"], "guests-owe-you.csv")
