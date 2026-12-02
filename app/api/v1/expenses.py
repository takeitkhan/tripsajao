"""Money the business spends: add an expense or a bill, mark a bill paid, cancel a wrong entry."""
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select

from app.core.deps import TenantContext, authorize, paginate
from app.models import Account, Expense, Property, TourEvent, Vendor
from app.schemas.accounting import AccountOut, ExpenseIn, ExpenseOut, ExpensePatch, ExpensePay, ExpenseTotals, VoidIn
from app.schemas.common import Page, Pagination
from app.services import accounting as acct
from app.services.pricing import ZERO, q

router = APIRouter(prefix="/expenses", tags=["expenses"])
READ, WRITE = "expenses:read", "expenses:write"


async def _names(ctx: TenantContext, rows: list[Expense]) -> list[ExpenseOut]:
    ch = await acct.ensure_chart(ctx.session, ctx.tenant.id)
    props = {i: n for i, n in (await ctx.session.execute(select(Property.id, Property.name).where(Property.tenant_id == ctx.tenant.id))).all()}
    events = {i: n for i, n in (await ctx.session.execute(select(TourEvent.id, TourEvent.title).where(TourEvent.tenant_id == ctx.tenant.id))).all()}
    out = []
    for e in rows:
        o = ExpenseOut.model_validate(e)
        o.category = ch.by_id[e.category_id].name if e.category_id in ch.by_id else ""
        o.paid_from = ch.by_id[e.paid_from_id].name if e.paid_from_id in ch.by_id else None
        o.property_name, o.event_title, o.paid = props.get(e.property_id), events.get(e.event_id), e.paid_from_id is not None
        out.append(o)
    return out


async def _check(ctx: TenantContext, *, category_id=None, paid_from_id=None, property_id=None, event_id=None, vendor_id=None) -> None:
    ch = await acct.ensure_chart(ctx.session, ctx.tenant.id)
    if category_id is not None:
        a = ch.by_id.get(category_id)
        if a is None or a.type != "EXPENSE" or not a.is_active:
            raise HTTPException(422, "Choose an expense category")
    if paid_from_id is not None:
        a = ch.by_id.get(paid_from_id)
        if a is None or a.type != "ASSET" or a.kind not in acct.MONEY_KINDS:
            raise HTTPException(422, "Choose the cash, bank or wallet account it was paid from")
    for model, oid, what in ((Property, property_id, "Property"), (TourEvent, event_id, "Trip or event"), (Vendor, vendor_id, "Vendor")):
        if oid is not None:
            row = await ctx.session.get(model, oid)
            if row is None or row.tenant_id != ctx.tenant.id:
                raise HTTPException(404, f"{what} not found")


def _filters(stmt, start, end, category_id, property_id, event_id, state, q_):
    if start:
        stmt = stmt.where(Expense.expense_date >= start)
    if end:
        stmt = stmt.where(Expense.expense_date <= end)
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)
    if property_id:
        stmt = stmt.where(Expense.property_id == property_id)
    if event_id:
        stmt = stmt.where(Expense.event_id == event_id)
    if state == "unpaid":
        stmt = stmt.where(Expense.status == "POSTED", Expense.paid_from_id.is_(None))
    elif state == "paid":
        stmt = stmt.where(Expense.status == "POSTED", Expense.paid_from_id.is_not(None))
    elif state == "void":
        stmt = stmt.where(Expense.status == "VOID")
    if q_:
        like = f"%{q_.strip()}%"
        stmt = stmt.where(or_(Expense.payee.ilike(like), Expense.description.ilike(like), Expense.reference.ilike(like)))
    return stmt


@router.get("", response_model=Page[ExpenseOut], summary="List expenses and bills, newest first")
async def list_expenses(start: date | None = None, end: date | None = None, category_id: UUID | None = None, property_id: UUID | None = None, event_id: UUID | None = None,
                        state: str | None = Query(None, pattern="^(paid|unpaid|void)$"), q_: str | None = Query(None, alias="q", max_length=80), pg: Pagination = Depends(),
                        ctx: TenantContext = Depends(authorize(READ))):
    stmt = _filters(select(Expense).where(Expense.tenant_id == ctx.tenant.id), start, end, category_id, property_id, event_id, state, q_).order_by(Expense.expense_date.desc(), Expense.created_at.desc())
    page = await paginate(ctx.session, stmt, pg)
    page["items"] = await _names(ctx, page["items"])
    return page


@router.get("/totals", response_model=ExpenseTotals, summary="What was spent in a period, by category, and how much is still unpaid")
async def totals(start: date | None = None, end: date | None = None, property_id: UUID | None = None, event_id: UUID | None = None, ctx: TenantContext = Depends(authorize(READ))):
    rows = (await ctx.session.execute(_filters(select(Expense).where(Expense.tenant_id == ctx.tenant.id, Expense.status == "POSTED"), start, end, None, property_id, event_id, None, None))).scalars().all()
    ch = await acct.ensure_chart(ctx.session, ctx.tenant.id)
    by: dict[str, Decimal] = {}
    for e in rows:
        by[ch.by_id[e.category_id].name] = by.get(ch.by_id[e.category_id].name, ZERO) + e.amount
    return ExpenseTotals(total=q(sum((e.amount for e in rows), ZERO)), unpaid=q(sum((e.amount for e in rows if e.paid_from_id is None), ZERO)),
                         by_category=[{"category": k, "amount": str(q(v))} for k, v in sorted(by.items(), key=lambda kv: -kv[1])])


@router.get("/categories", response_model=list[AccountOut], summary="Expense categories and the accounts money can be paid from")
async def categories(ctx: TenantContext = Depends(authorize(READ))):
    ch = await acct.ensure_chart(ctx.session, ctx.tenant.id)
    keep = [a for a in sorted(ch.by_id.values(), key=lambda a: a.code) if a.is_active and ((a.type == "EXPENSE" and a.kind is None) or (a.type == "ASSET" and a.kind in acct.MONEY_KINDS))]
    return [AccountOut(id=a.id, code=a.code, name=a.name, type=a.type, kind=a.kind, is_system=a.is_system, is_active=a.is_active) for a in keep]


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED, summary="Add an expense. Give the account it was paid from, or leave that empty for a bill to pay later")
async def create(body: ExpenseIn, ctx: TenantContext = Depends(authorize(WRITE))):
    await _check(ctx, category_id=body.category_id, paid_from_id=body.paid_from_id, property_id=body.property_id, event_id=body.event_id, vendor_id=body.vendor_id)
    day = body.expense_date or acct.local_date(ctx.tenant, None)
    e = Expense(tenant_id=ctx.tenant.id, expense_date=day, category_id=body.category_id, amount=q(body.amount), currency=(ctx.tenant.settings_json or {}).get("currency") or "BDT",
                payee=(body.payee or "").strip() or None, vendor_id=body.vendor_id, description=(body.description or "").strip() or None, property_id=body.property_id, event_id=body.event_id,
                paid_from_id=body.paid_from_id, paid_on=day if body.paid_from_id else None, reference=body.reference, receipt_url=body.receipt_url,
                created_by=str(ctx.principal.user_id or ctx.principal.kind))
    ctx.session.add(e)
    await ctx.session.flush()
    await acct.sync_expense(ctx.session, ctx.tenant, e)
    await ctx.session.refresh(e)
    return (await _names(ctx, [e]))[0]


async def _get(ctx: TenantContext, expense_id: UUID) -> Expense:
    e = await ctx.session.get(Expense, expense_id)
    if e is None or e.tenant_id != ctx.tenant.id:
        raise HTTPException(404, "Expense not found")
    return e


@router.get("/{expense_id}", response_model=ExpenseOut, summary="One expense")
async def get_one(expense_id: UUID, ctx: TenantContext = Depends(authorize(READ))):
    return (await _names(ctx, [await _get(ctx, expense_id)]))[0]


@router.patch("/{expense_id}", response_model=ExpenseOut, summary="Correct an expense (the books keep the history of the change)")
async def patch(expense_id: UUID, body: ExpensePatch, ctx: TenantContext = Depends(authorize(WRITE))):
    e = await _get(ctx, expense_id)
    if e.status == "VOID":
        raise HTTPException(409, "This expense was cancelled")
    data = body.model_dump(exclude_unset=True)
    await _check(ctx, category_id=data.get("category_id"), property_id=data.get("property_id"), event_id=data.get("event_id"))
    for k, v in data.items():
        setattr(e, k, q(v) if k == "amount" else v)
    await ctx.session.flush()
    await acct.sync_expense(ctx.session, ctx.tenant, e)
    await ctx.session.refresh(e)
    return (await _names(ctx, [e]))[0]


@router.post("/{expense_id}/pay", response_model=ExpenseOut, summary="A bill was paid: say which account the money came from")
async def pay(expense_id: UUID, body: ExpensePay, ctx: TenantContext = Depends(authorize(WRITE))):
    e = await _get(ctx, expense_id)
    if e.status == "VOID":
        raise HTTPException(409, "This expense was cancelled")
    if e.paid_from_id:
        raise HTTPException(409, "This bill is already paid")
    await _check(ctx, paid_from_id=body.paid_from_id)
    e.paid_from_id, e.paid_on = body.paid_from_id, body.paid_on or acct.local_date(ctx.tenant, None)
    if body.reference:
        e.reference = body.reference
    await ctx.session.flush()
    await acct.sync_expense(ctx.session, ctx.tenant, e)
    await ctx.session.refresh(e)
    return (await _names(ctx, [e]))[0]


@router.post("/{expense_id}/void", response_model=ExpenseOut, summary="Cancel a wrong entry. The money goes back in the books with a reversing line")
async def void(expense_id: UUID, body: VoidIn, ctx: TenantContext = Depends(authorize(WRITE))):
    e = await _get(ctx, expense_id)
    if e.status == "VOID":
        return (await _names(ctx, [e]))[0]
    e.status, e.void_reason = "VOID", body.reason
    await ctx.session.flush()
    await acct.sync_expense(ctx.session, ctx.tenant, e)
    await ctx.session.refresh(e)
    return (await _names(ctx, [e]))[0]
