import asyncio
import logging
import smtplib
from decimal import Decimal
from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import func, select

from app.core.config import settings
from app.core.db import system_session
from app.core.redis import new_redis
from app.models import Booking, PartnerLedger, Tenant
from app.services.events import publish
from app.services.holds import hold_key, release_expired
from app.workers.celery_app import celery_app

log = logging.getLogger(__name__)


async def _publish_released(released: list[tuple[UUID, UUID, UUID]]) -> None:
    redis = new_redis()
    try:
        for tenant_id, booking_id, unit_id in released:
            await redis.delete(hold_key(tenant_id, booking_id))
            await publish(tenant_id, "unit.released",
                          {"unit_id": unit_id, "booking_id": booking_id, "status": "AVAILABLE", "reason": "HOLD_EXPIRED"}, redis)
    finally:
        await redis.aclose()


@celery_app.task(name="app.workers.tasks.release_hold", bind=True, max_retries=5, acks_late=True)
def release_hold(self, tenant_id: str, booking_id: str) -> int:
    """Triggered by the Redis `expired` key event. Idempotent: no-op if already confirmed/cancelled/released."""
    async def run():
        async with system_session() as s:
            released = await release_expired(s, tenant_id=UUID(tenant_id), booking_id=UUID(booking_id))
        await _publish_released(released)
        return len(released)
    try:
        return asyncio.run(run())
    except Exception as exc:  # noqa: BLE001
        raise self.retry(exc=exc, countdown=2 ** self.request.retries)


@celery_app.task(name="app.workers.tasks.sweep_expired_holds")
def sweep_expired_holds() -> int:
    """Guarantee: releases every expired hold across all tenants, even if Redis events were missed."""
    async def run():
        async with system_session() as s:
            released = await release_expired(s)
        await _publish_released(released)
        return len(released)
    n = asyncio.run(run())
    if n:
        log.info("swept %s expired holds", n)
    return n


@celery_app.task(name="app.workers.tasks.reconcile_ledgers")
def reconcile_ledgers() -> list[str]:
    """Nightly aggregation: verifies each partner's last running balance == SUM(credit) - SUM(debit)."""
    async def run():
        problems: list[str] = []
        async with system_session() as s:
            sums = (await s.execute(select(PartnerLedger.partner_id, func.sum(PartnerLedger.credit - PartnerLedger.debit))
                                    .group_by(PartnerLedger.partner_id))).all()
            for partner_id, total in sums:
                last = (await s.execute(select(PartnerLedger.balance).where(PartnerLedger.partner_id == partner_id)
                                        .order_by(PartnerLedger.seq.desc()).limit(1))).scalar_one()
                if Decimal(last) != Decimal(total):
                    problems.append(f"partner {partner_id}: running {last} != sum {total}")
        return problems
    problems = asyncio.run(run())
    for p in problems:
        log.error("LEDGER DRIFT %s", p)
    return problems


@celery_app.task(name="app.workers.tasks.send_email", autoretry_for=(OSError,), retry_backoff=True, max_retries=5)
def send_email(to: str, subject: str, body: str, sender: str | None = None) -> None:
    import os
    host = os.getenv("SMTP_HOST")
    if not host:
        log.info("SMTP_HOST not set; email to %s skipped: %s", to, subject)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender or os.getenv("SMTP_FROM", "no-reply@example.com"), to, subject
    msg.set_content(body)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587"))) as smtp:
        smtp.starttls()
        if os.getenv("SMTP_USER"):
            smtp.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
        smtp.send_message(msg)


def _phone_digits(phone: str | None) -> str | None:
    """Bangladesh-friendly: 017... and +88017... both become 88017..."""
    import re
    d = re.sub(r"\D", "", phone or "")
    if len(d) == 11 and d.startswith("01"):
        d = "88" + d
    return d if len(d) >= 10 else None


@celery_app.task(name="app.workers.tasks.send_sms", autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def send_sms(to: str, message: str) -> None:
    """Sends one SMS through any HTTP gateway. SMS_URL may contain {to} and {message} (sent as a GET);
    set SMS_METHOD=POST to send JSON {"to","message"} instead (SMS_TOKEN becomes a Bearer token)."""
    import os
    import httpx
    from urllib.parse import quote
    url = os.getenv("SMS_URL")
    num = _phone_digits(to)
    if not url or not num:
        log.info("SMS not sent (no gateway or no valid number): %s", to)
        return
    if os.getenv("SMS_METHOD", "GET").upper() == "POST":
        headers = {"Authorization": f"Bearer {os.getenv('SMS_TOKEN')}"} if os.getenv("SMS_TOKEN") else {}
        r = httpx.post(url, json={"to": num, "message": message}, headers=headers, timeout=15)
    else:
        r = httpx.get(url.replace("{to}", quote(num)).replace("{message}", quote(message)), timeout=15)
    if r.status_code >= 500:
        raise OSError(f"SMS gateway error {r.status_code}")
    if r.status_code >= 400:
        log.warning("SMS gateway refused the message: %s %s", r.status_code, r.text[:200])


def _notify_guest(info: dict, business: str, subject: str, text: str) -> None:
    """Email and/or SMS, whichever the guest left. Nothing is sent when no email server or SMS gateway is set up."""
    if info.get("email") and not str(info["email"]).endswith("@phone.tripsajao.com"):
        send_email.delay(info["email"], subject, text, None)
    if info.get("phone"):
        send_sms.delay(info["phone"], text[:450])


@celery_app.task(name="app.workers.tasks.send_booking_confirmation")
def send_booking_confirmation(tenant_id: str, booking_id: str) -> None:
    from app.models import Property, Unit

    async def run():
        async with system_session() as s:
            b = (await s.execute(select(Booking).where(Booking.id == UUID(booking_id), Booking.tenant_id == UUID(tenant_id)))).scalar_one_or_none()
            t = (await s.execute(select(Tenant).where(Tenant.id == UUID(tenant_id)))).scalar_one_or_none()
            pn = un = None
            if b:
                pn = (await s.execute(select(Property.name).where(Property.id == b.property_id))).scalar_one_or_none()
                un = (await s.execute(select(Unit.unit_name).where(Unit.id == b.unit_id))).scalar_one_or_none()
            return (b, t, pn, un)
    b, t, pn, un = asyncio.run(run())
    if not b or not t or b.status != "CONFIRMED":
        return
    info = b.customer_info_json or {}
    due = b.total_amount - b.paid_amount
    text = (f"{t.name}: booking {b.booking_ref} confirmed. {pn or ''} {un or ''}, {b.check_in} to {b.check_out}. "
            f"Paid {b.paid_amount} of {b.total_amount} {b.currency}" + (f", due {due}." if due > 0 else ", fully paid.") +
            f"\nবুকিং {b.booking_ref} নিশ্চিত হয়েছে। ধন্যবাদ।")
    _notify_guest(info, t.name, f"Booking {b.booking_ref} confirmed - {t.name}", f"Hi {info.get('name', '')},\n\n{text}\n")


@celery_app.task(name="app.workers.tasks.send_event_confirmation")
def send_event_confirmation(tenant_id: str, booking_id: str) -> None:
    from app.models.tours import EventBooking, TourEvent

    async def run():
        async with system_session() as s:
            b = (await s.execute(select(EventBooking).where(EventBooking.id == UUID(booking_id), EventBooking.tenant_id == UUID(tenant_id)))).scalar_one_or_none()
            t = (await s.execute(select(Tenant).where(Tenant.id == UUID(tenant_id)))).scalar_one_or_none()
            ev = (await s.execute(select(TourEvent).where(TourEvent.id == b.event_id))).scalar_one_or_none() if b else None
            return (b, t, ev)
    b, t, ev = asyncio.run(run())
    if not b or not t or b.status != "CONFIRMED":
        return
    info = b.customer_info_json or {}
    due = b.total_amount - b.paid_amount
    title = getattr(ev, "title", "") or "event"
    text = (f"{t.name}: booking {b.booking_ref} confirmed for {title}, {b.seats} seat(s). "
            f"Paid {b.paid_amount} of {b.total_amount} {b.currency}" + (f", due {due}." if due > 0 else ", fully paid.") +
            f"\nবুকিং {b.booking_ref} নিশ্চিত হয়েছে। ধন্যবাদ।")
    _notify_guest(info, t.name, f"Booking {b.booking_ref} confirmed - {t.name}", f"Hi {info.get('name', '')},\n\n{text}\n")


@celery_app.task(name="app.workers.tasks.channel_statements")
def channel_statements() -> dict:
    """Daily: write commission for checked-out agency partner bookings, reverse it for cancelled ones, and make due statements."""
    from app.services import settlement as st

    async def run():
        async with system_session() as s:
            a = await st.accrue(s)
            b = await st.settle(s)
        return {"ledger_rows": a, "statements": b}
    out = asyncio.run(run())
    if out["ledger_rows"] or out["statements"]:
        log.info("channel statements: %s", out)
    return out
