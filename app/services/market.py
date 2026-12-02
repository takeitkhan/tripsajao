"""Marketplace plumbing: finding an approved agency, running a request as that agency (RLS bound), and the dues sums."""
import re
import secrets
from dataclasses import dataclass
from decimal import Decimal
from typing import AsyncIterator

from fastapi import HTTPException, Request
from sqlalchemy import func, select, text

from app.core.db import PlatformSession, SessionLocal
from app.core.deps import Principal, TenantContext, tenant_by_id
from app.core.db import bind_tenant
from app.core.redis import get_redis
from app.models import MarketClaim
from app.services.platform import client_ip
from app.services.pricing import ZERO, q

MARKET_HOLD_SECONDS = 30 * 60          # a guest has 30 minutes to pay by hand and send the details
MARKET_REVIEW_SECONDS = 48 * 3600      # once the guest says "I paid", the agency has 48 hours to check
GUEST_SCOPES = frozenset({"availability:read", "properties:read", "pricing:read", "bookings:create", "events:read", "events:book"})
MAIL_SUFFIX = "@phone.tripsajao.com"   # guests book with a name and phone; this stands in for the e-mail the old booking forms need


def slugify(text_: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text_ or "").lower()).strip("-")
    return (s or "agency")[:40].strip("-")


def guest_email(email: str | None, phone: str) -> str:
    if email and email.strip():
        return email.strip().lower()
    digits = re.sub(r"\D", "", phone)[:20] or "guest"
    return f"{digits}{MAIL_SUFFIX}"


async def limit(request: Request, key: str, maximum: int, secs: int) -> None:
    """Small per-visitor rate limit for the public booking endpoints."""
    ip = client_ip(request) or "?"
    try:
        r = get_redis()
        k = f"mkt:{key}:{ip}"
        n = await r.incr(k)
        if n == 1:
            await r.expire(k, secs)
        if n > maximum:
            raise HTTPException(429, "Too many requests. Please try again in a little while.")
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - Redis hiccup must not stop a booking
        return


async def market_ctx(slug: str) -> AsyncIterator[TenantContext]:
    """Run a public marketplace request as the agency behind `slug` (only while it is approved and active)."""
    async with PlatformSession() as ps:
        row = (await ps.execute(text("SELECT id FROM tenants WHERE market_slug = :s AND market_status = 'APPROVED' AND status = 'ACTIVE'"), {"s": slug})).first()
    if row is None:
        raise HTTPException(404, "Agency not found")
    session = SessionLocal()
    try:
        tenant = await tenant_by_id(session, str(row[0]))
        if tenant is None:
            raise HTTPException(404, "Agency not found")
        await bind_tenant(session, tenant.id)
        yield TenantContext(session=session, tenant=tenant, principal=Principal("api_client", tenant.id, GUEST_SCOPES))
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
    finally:
        await session.close()


async def unique_slug(session, name: str, tenant_id) -> str:
    base = slugify(name)
    for _ in range(20):
        cand = base if _ == 0 else f"{base[:33]}-{secrets.token_hex(2)}"
        taken = (await session.execute(text("SELECT 1 FROM tenants WHERE market_slug = :s AND id <> :t"), {"s": cand, "t": tenant_id})).first()
        if not taken:
            return cand
    return f"{base[:30]}-{secrets.token_hex(4)}"


@dataclass
class Dues:
    accrued: Decimal          # fees on bookings (confirmed money x fee percent), cancelled ones excluded
    claimed: Decimal          # asked for so far (open or paid claims)
    paid: Decimal             # claims the agency has settled
    unclaimed: Decimal        # accrued but not yet asked for
    outstanding: Decimal      # asked for and still unpaid
    bookings: int


async def dues_for(session, tenant_ids: list | None = None) -> dict:
    """Fee sums per agency. `session` must be a platform session (it reads several agencies at once)."""
    where = "WHERE source = 'MARKETPLACE'" + (" AND tenant_id = ANY(:ids)" if tenant_ids else "")
    args = {"ids": tenant_ids} if tenant_ids else {}
    fees = {}
    for tbl in ("bookings", "event_bookings"):
        for r in (await session.execute(text(f"SELECT tenant_id, coalesce(sum(platform_fee_amount),0) AS f, count(*) FILTER (WHERE status <> 'CANCELLED') AS n FROM {tbl} {where} GROUP BY tenant_id"), args)).all():
            f, n = fees.get(r[0], (ZERO, 0))
            fees[r[0]] = (f + Decimal(r[1]), n + r[2])
    cwhere = "WHERE status <> 'CANCELLED'" + (" AND tenant_id = ANY(:ids)" if tenant_ids else "")
    claims = {}
    for r in (await session.execute(text(f"SELECT tenant_id, coalesce(sum(amount),0), coalesce(sum(amount) FILTER (WHERE status='PAID'),0) FROM market_claims {cwhere} GROUP BY tenant_id"), args)).all():
        claims[r[0]] = (Decimal(r[1]), Decimal(r[2]))
    out = {}
    for tid in set(fees) | set(claims) | set(tenant_ids or []):
        f, n = fees.get(tid, (ZERO, 0))
        c, p = claims.get(tid, (ZERO, ZERO))
        out[tid] = Dues(accrued=q(f), claimed=q(c), paid=q(p), unclaimed=q(max(f - c, ZERO)), outstanding=q(c - p), bookings=n)
    return out


async def market_bookings(session, tenant_id, limit: int = 100) -> list[dict]:
    """Marketplace bookings of one agency (rooms and events together) with the fee Trip Sajao earns on each."""
    rows = (await session.execute(text("""
        SELECT * FROM (
          SELECT 'room' AS kind, b.id, b.booking_ref, b.customer_info_json->>'name' AS guest, b.customer_info_json->>'phone' AS phone,
                 b.total_amount, b.paid_amount, b.platform_fee_percent AS pct, b.platform_fee_amount AS fee, b.currency, b.status::text AS status, b.created_at
          FROM bookings b WHERE b.tenant_id = :t AND b.source = 'MARKETPLACE'
          UNION ALL
          SELECT 'event', e.id, e.booking_ref, e.customer_info_json->>'name', e.customer_info_json->>'phone',
                 e.total_amount, e.paid_amount, e.platform_fee_percent, e.platform_fee_amount, e.currency, e.status, e.created_at
          FROM event_bookings e WHERE e.tenant_id = :t AND e.source = 'MARKETPLACE'
        ) x ORDER BY created_at DESC LIMIT :n"""), {"t": tenant_id, "n": limit})).mappings().all()
    return [dict(r) for r in rows]


def dues_dict(d: Dues) -> dict:
    return {"accrued": str(d.accrued), "claimed": str(d.claimed), "paid": str(d.paid), "unclaimed": str(d.unclaimed), "outstanding": str(d.outstanding), "bookings": d.bookings}


def claim_dict(c: MarketClaim) -> dict:
    return {"id": c.id, "amount": str(c.amount), "currency": c.currency, "status": c.status, "note": c.note, "reference": c.reference,
            "created_at": c.created_at, "paid_at": c.paid_at}
