"""Invoices, payment receipts, credit notes and refunds. Numbers run without gaps; a document is never edited, only cancelled."""
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select, text

from app.core.deps import TenantContext, authorize, paginate
from app.models import Booking, BookingStatus, Document, EventBooking, Property, Refund, TourEvent, Unit
from app.schemas.accounting import BookingMoney, DocumentFull, DocumentOut, IssueInvoice, IssueReceipt, RefundIn, RefundOut, VoidIn
from app.schemas.common import Page, Pagination
from app.services import accounting as acct
from app.services.pricing import ZERO, q

router = APIRouter(prefix="/invoices", tags=["invoices"])
READ, WRITE, MONEY = "invoices:read", "invoices:write", "accounting:write"


def _who(ctx: TenantContext) -> str:
    return str(ctx.principal.user_id or ctx.principal.kind)


async def next_number(ctx: TenantContext, prefix: str, on: date) -> str:
    return await acct.next_number(ctx.session, ctx.tenant.id, prefix, on)


async def _target(ctx: TenantContext, booking_id: UUID | None, event_booking_id: UUID | None):
    """The room or event booking a document is about, with what it needs to print."""
    if booking_id:
        b = await ctx.session.get(Booking, booking_id)
        if b is None or b.tenant_id != ctx.tenant.id:
            raise HTTPException(404, "Booking not found")
        prop = await ctx.session.get(Property, b.property_id)
        unit = await ctx.session.get(Unit, b.unit_id)
        return "booking", b, f"{unit.unit_name} at {prop.name}" if unit and prop else "Stay"
    b = await ctx.session.get(EventBooking, event_booking_id)
    if b is None or b.tenant_id != ctx.tenant.id:
        raise HTTPException(404, "Booking not found")
    ev = await ctx.session.get(TourEvent, b.event_id)
    return "event_booking", b, ev.title if ev else "Event"


def _ids(typ: str, b) -> dict:
    return {"booking_id": b.id} if typ == "booking" else {"event_booking_id": b.id}


def _customer(b) -> dict:
    c = b.customer_info_json or {}
    return {k: c.get(k) for k in ("name", "email", "phone", "address") if c.get(k)}


def _is_confirmed(typ: str, b) -> bool:
    return b.status == BookingStatus.CONFIRMED if typ == "booking" else b.status == "CONFIRMED"


def _invoice_lines(typ: str, b, label: str) -> tuple[list[dict], Decimal]:
    """Invoice lines and the price before any discount."""
    if typ == "booking":
        nights = (b.price_breakdown_json or {}).get("nights") or []
        by_price: dict[str, int] = {}
        for n in nights:
            by_price[str(n.get("price"))] = by_price.get(str(n.get("price")), 0) + 1
        lines = [{"description": f"{label}, {b.check_in:%d %b %Y} to {b.check_out:%d %b %Y}" + (f" ({len(nights)} nights)" if len(by_price) == 1 else f" ({c} night{'s' if c != 1 else ''})"),
                  "quantity": str(c), "unit_price": str(q(Decimal(p))), "amount": str(q(Decimal(p) * c))} for p, c in by_price.items()]
        gross = q(sum((Decimal(l["amount"]) for l in lines), ZERO))
        if not lines or gross != q(b.total_amount + b.discount_amount):
            gross = q(b.total_amount + b.discount_amount)
            lines = [{"description": f"{label}, {b.check_in:%d %b %Y} to {b.check_out:%d %b %Y}", "quantity": "1", "unit_price": str(gross), "amount": str(gross)}]
        return lines, gross
    gross = q(b.total_amount)
    return [{"description": label, "quantity": str(b.seats), "unit_price": str(q(b.unit_price)), "amount": str(gross)}], gross


async def _refresh_sync(ctx: TenantContext, typ: str, b) -> None:
    await (acct.sync_booking if typ == "booking" else acct.sync_event_booking)(ctx.session, ctx.tenant, b)


# ------------------------------------------------------------------------------------------ refunds (static paths first)
async def _refund_out(ctx: TenantContext, rows: list[Refund]) -> list[RefundOut]:
    ch = await acct.ensure_chart(ctx.session, ctx.tenant.id)
    notes = {d.refund_id: d.number for d in (await ctx.session.execute(select(Document).where(Document.tenant_id == ctx.tenant.id, Document.kind == "CREDIT_NOTE",
                                                                                           Document.refund_id.in_([r.id for r in rows] or [None])))).scalars()}
    out = []
    for r in rows:
        o = RefundOut.model_validate(r)
        o.account, o.credit_note_number = (ch.by_id[r.account_id].name if r.account_id in ch.by_id else None), notes.get(r.id)
        out.append(o)
    return out


@router.get("/refunds", response_model=Page[RefundOut], summary="Refunds given and cancellation fees kept")
async def list_refunds(pg: Pagination = Depends(), ctx: TenantContext = Depends(authorize(READ))):
    page = await paginate(ctx.session, select(Refund).where(Refund.tenant_id == ctx.tenant.id).order_by(Refund.refunded_on.desc(), Refund.created_at.desc()), pg)
    page["items"] = await _refund_out(ctx, page["items"])
    return page


@router.post("/refunds", response_model=RefundOut, status_code=201,
             summary="After a cancellation: give money back to the guest (with a credit note) or keep it as a cancellation fee")
async def create_refund(body: RefundIn, ctx: TenantContext = Depends(authorize(MONEY))):
    typ, b, label = await _target(ctx, body.booking_id, body.event_booking_id)
    if (typ == "booking" and b.status != BookingStatus.CANCELLED) or (typ == "event_booking" and b.status not in ("CANCELLED", "EXPIRED")):
        raise HTTPException(409, "Cancel the booking first. Refunds are for cancelled bookings")
    await _refresh_sync(ctx, typ, b)
    held = await acct.held_for(ctx.session, ctx.tenant.id, **_ids(typ, b))
    amount = q(body.amount)
    if held <= 0:
        raise HTTPException(409, "There is no money held for this booking")
    if amount > held:
        raise HTTPException(422, f"Only {held} is held for this booking")
    ch = await acct.ensure_chart(ctx.session, ctx.tenant.id)
    account_id = None
    if body.kind == "REFUND":
        acc = ch.by_id.get(body.account_id) if body.account_id else ch.k("CASH")
        if acc is None or acc.type != "ASSET" or acc.kind not in acct.MONEY_KINDS:
            raise HTTPException(422, "Choose the cash, bank or wallet account the refund is paid from")
        account_id = acc.id
    r = await acct.record_refund(ctx.session, ctx.tenant, typ=typ, b=b, label=label, kind=body.kind, amount=amount, account_id=account_id,
                                 on=body.refunded_on or acct.local_date(ctx.tenant, None), reference=body.reference, reason=body.reason, by=_who(ctx))
    await ctx.session.refresh(r)
    return (await _refund_out(ctx, [r]))[0]


# ------------------------------------------------------------------------------------------ one booking's money
@router.get("/booking/{kind}/{booking_id}", response_model=BookingMoney, summary="Everything about one booking's money: payments, invoice, receipts, refunds, what can still be refunded")
async def booking_money(kind: str, booking_id: UUID, ctx: TenantContext = Depends(authorize(READ))):
    if kind not in ("booking", "event_booking"):
        raise HTTPException(404, "Not found")
    typ, b, _ = await _target(ctx, booking_id if kind == "booking" else None, booking_id if kind == "event_booking" else None)
    col = Document.booking_id if typ == "booking" else Document.event_booking_id
    docs = (await ctx.session.execute(select(Document).where(Document.tenant_id == ctx.tenant.id, col == b.id).order_by(Document.created_at))).scalars().all()
    cancelled = b.status == BookingStatus.CANCELLED if typ == "booking" else b.status in ("CANCELLED", "EXPIRED")
    held = ZERO
    if cancelled:
        await _refresh_sync(ctx, typ, b)
        held = await acct.held_for(ctx.session, ctx.tenant.id, **_ids(typ, b))
    refunds = (await ctx.session.execute(select(Refund).where(Refund.tenant_id == ctx.tenant.id, (Refund.booking_id if typ == "booking" else Refund.event_booking_id) == b.id)
                                         .order_by(Refund.created_at))).scalars().all()
    pays = [{"ref": p.get("reference") if typ == "booking" else p.get("id"), "method": p.get("gateway") if typ == "booking" else p.get("method"), "amount": p.get("amount") if typ == "booking" else (p.get("verified_amount") or p.get("amount")),
             "at": p.get("at") if typ == "booking" else p.get("decided_at")} for p in (b.payments_json or []) if typ == "booking" or p.get("status") == "VERIFIED"]
    return BookingMoney(type=typ, id=b.id, ref=b.booking_ref, status=b.status.value if hasattr(b.status, "value") else b.status, currency=b.currency, total=b.total_amount, paid=b.paid_amount,
                        balance_due=q(b.total_amount - b.paid_amount) if not cancelled else ZERO, held=held, can_refund=cancelled and held > 0,
                        invoice=next((DocumentOut.model_validate(d) for d in docs if d.kind == "INVOICE" and d.status == "ISSUED"), None), payments=pays,
                        receipts=[DocumentOut.model_validate(d) for d in docs if d.kind == "RECEIPT" and d.status == "ISSUED"],
                        credit_notes=[DocumentOut.model_validate(d) for d in docs if d.kind == "CREDIT_NOTE" and d.status == "ISSUED"], refunds=await _refund_out(ctx, list(refunds)))


# ------------------------------------------------------------------------------------------ documents
@router.get("", response_model=Page[DocumentOut], summary="List invoices, receipts and credit notes, newest first")
async def list_docs(kind: str | None = Query(None, pattern="^(INVOICE|RECEIPT|CREDIT_NOTE)$"), state: str | None = Query(None, pattern="^(ISSUED|VOID)$"), start: date | None = None,
                    end: date | None = None, q_: str | None = Query(None, alias="q", max_length=80), pg: Pagination = Depends(), ctx: TenantContext = Depends(authorize(READ))):
    stmt = select(Document).where(Document.tenant_id == ctx.tenant.id).order_by(Document.issue_date.desc(), Document.created_at.desc())
    if kind:
        stmt = stmt.where(Document.kind == kind)
    if state:
        stmt = stmt.where(Document.status == state)
    if start:
        stmt = stmt.where(Document.issue_date >= start)
    if end:
        stmt = stmt.where(Document.issue_date <= end)
    if q_:
        like = f"%{q_.strip()}%"
        stmt = stmt.where(or_(Document.number.ilike(like), Document.booking_ref.ilike(like), Document.customer_json["name"].astext.ilike(like)))
    return await paginate(ctx.session, stmt, pg)


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED, summary="Issue an invoice for a confirmed booking (one invoice per booking)")
async def issue_invoice(body: IssueInvoice, ctx: TenantContext = Depends(authorize(WRITE))):
    typ, b, label = await _target(ctx, body.booking_id, body.event_booking_id)
    if not _is_confirmed(typ, b):
        raise HTTPException(409, "An invoice can be issued once the booking is confirmed")
    existing = (await ctx.session.execute(select(Document.id).where(Document.tenant_id == ctx.tenant.id, Document.kind == "INVOICE", Document.status == "ISSUED",
                                                                      (Document.booking_id if typ == "booking" else Document.event_booking_id) == b.id))).first()
    if existing:
        raise HTTPException(409, "This booking already has an invoice. Cancel it first to issue a new one")
    today = acct.local_date(ctx.tenant, None)
    lines, gross = _invoice_lines(typ, b, label)
    disc = q(b.discount_amount) if typ == "booking" else ZERO
    vat_pct = Decimal(b.vat_percent or 0)
    d = Document(tenant_id=ctx.tenant.id, kind="INVOICE", number=await next_number(ctx, "INV", today), booking_ref=b.booking_ref, issue_date=today, due_date=body.due_date, currency=b.currency,
                 customer_json=_customer(b), lines_json=lines, subtotal=gross, discount=disc, vat_percent=vat_pct, vat_amount=acct.vat_in(q(b.total_amount), vat_pct), total=q(b.total_amount),
                 note=body.note or (ctx.tenant.settings_json or {}).get("invoice_note"), created_by=_who(ctx), **_ids(typ, b))
    ctx.session.add(d)
    await ctx.session.flush()
    await ctx.session.refresh(d)
    return d


@router.post("/receipts", response_model=DocumentOut, status_code=status.HTTP_201_CREATED, summary="Issue a receipt for one payment received")
async def issue_receipt(body: IssueReceipt, ctx: TenantContext = Depends(authorize(WRITE))):
    typ, b, label = await _target(ctx, body.booking_id, body.event_booking_id)
    pay = next((p for p in (b.payments_json or []) if (p.get("reference") if typ == "booking" else p.get("id")) == body.payment_ref and (typ == "booking" or p.get("status") == "VERIFIED")), None)
    if pay is None:
        raise HTTPException(404, "Payment not found")
    old = (await ctx.session.execute(select(Document).where(Document.tenant_id == ctx.tenant.id, Document.kind == "RECEIPT", Document.status == "ISSUED", Document.payment_ref == body.payment_ref,
                                                            (Document.booking_id if typ == "booking" else Document.event_booking_id) == b.id))).scalar_one_or_none()
    if old:
        return old
    amount = q(Decimal(str(pay.get("amount") if typ == "booking" else (pay.get("verified_amount") or pay.get("amount")))))
    method = (pay.get("gateway") if typ == "booking" else pay.get("method")) or "payment"
    today = acct.local_date(ctx.tenant, None)
    d = Document(tenant_id=ctx.tenant.id, kind="RECEIPT", number=await next_number(ctx, "RCT", today), booking_ref=b.booking_ref, payment_ref=body.payment_ref, issue_date=today, currency=b.currency,
                 customer_json=_customer(b), subtotal=amount, total=amount, created_by=_who(ctx),
                 lines_json=[{"description": f"Payment received ({str(method).replace('_', ' ')}) for booking {b.booking_ref}: {label}", "quantity": "1", "unit_price": str(amount), "amount": str(amount)}],
                 **_ids(typ, b))
    ctx.session.add(d)
    await ctx.session.flush()
    await ctx.session.refresh(d)
    return d


@router.get("/{document_id}", response_model=DocumentFull, summary="One document with the business details to print and the booking's payment position now")
async def get_doc(document_id: UUID, ctx: TenantContext = Depends(authorize(READ))):
    d = await ctx.session.get(Document, document_id)
    if d is None or d.tenant_id != ctx.tenant.id:
        raise HTTPException(404, "Document not found")
    st = ctx.tenant.settings_json or {}
    biz, company = dict(st.get("business") or {}), dict(st.get("company") or {})
    out = DocumentFull.model_validate(d)
    out.business = {"name": company.get("name") or ctx.tenant.name, "legal_name": biz.get("legal_name"), "logo_url": company.get("logo_url") or biz.get("logo_url"), "address": company.get("address"),
                    "phone": company.get("phone"), "email": company.get("email"), "tin": biz.get("tin"), "bin": biz.get("bin"), "license_no": biz.get("license_no")}
    b = await ctx.session.get(Booking if d.booking_id else EventBooking, d.booking_id or d.event_booking_id)
    if b is not None:
        cancelled = b.status == BookingStatus.CANCELLED if d.booking_id else b.status in ("CANCELLED", "EXPIRED")
        out.paid_amount, out.balance_due = b.paid_amount, ZERO if cancelled else q(b.total_amount - b.paid_amount)
    if d.related_id:
        rel = await ctx.session.get(Document, d.related_id)
        out.related_number = rel.number if rel else None
    return out


@router.post("/{document_id}/void", response_model=DocumentOut, summary="Cancel a document issued by mistake (the number stays on record, marked cancelled)")
async def void_doc(document_id: UUID, body: VoidIn, ctx: TenantContext = Depends(authorize(WRITE))):
    d = await ctx.session.get(Document, document_id)
    if d is None or d.tenant_id != ctx.tenant.id:
        raise HTTPException(404, "Document not found")
    if d.kind == "CREDIT_NOTE":
        raise HTTPException(409, "A credit note records a refund that was paid, so it cannot be cancelled")
    d.status, d.void_reason = "VOID", body.reason
    await ctx.session.flush()
    await ctx.session.refresh(d)
    return d
