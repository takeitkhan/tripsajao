"""Partner hub: anyone can sign up as a B2B partner, browse the properties owners opened to partners, and apply for each one."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.account_deps import AccountCtx, get_account_ctx
from app.core.config import settings
from app.core.db import PlatformSession
from app.core.redis import get_redis
from app.core.security import DUMMY_HASH, create_token, decode_token, hash_password, verify_password
from app.models import PartnerAccount, PartnerApplication
from app.schemas.partner_hub import (AccountLogin, AccountOut, AccountRefresh, AccountSignup, AccountTokens, AccountUpdate,
                                     ApplicationOut, ApplyBody)
from app.services import directory
from app.services.market import limit
from app.services.platform import client_ip

router = APIRouter(prefix="/partner-hub", tags=["partner-hub"], include_in_schema=False)
ACCESS_MIN, REFRESH_DAYS = 20, 14
MAX_FAILS, WINDOW = 5, 900


async def _issue(acc: PartnerAccount) -> AccountTokens:
    access, _ = create_token(sub=str(acc.id), tenant_id="partner-hub", principal="partner_account", typ="a_access", expires=timedelta(minutes=ACCESS_MIN))
    refresh, jti = create_token(sub=str(acc.id), tenant_id="partner-hub", principal="partner_account", typ="a_refresh", expires=timedelta(days=REFRESH_DAYS))
    await get_redis().set(f"arefresh:{jti}", str(acc.id), ex=REFRESH_DAYS * 86400)
    return AccountTokens(access_token=access, refresh_token=refresh, expires_in=ACCESS_MIN * 60, account=AccountOut.model_validate(acc))


@router.post("/signup", response_model=AccountTokens, status_code=201)
async def signup(body: AccountSignup, request: Request):
    await limit(request, "hubsignup", 10, 3600)
    async with PlatformSession() as s:
        acc = PartnerAccount(name=body.name.strip(), email=body.email.lower(), phone=body.phone, company=body.company, about=body.about,
                             password_hash=hash_password(body.password))
        s.add(acc)
        try:
            await s.flush()
        except IntegrityError:
            raise HTTPException(409, "An account with this email already exists. Sign in instead.")
        await s.commit()
        return await _issue(acc)


@router.post("/login", response_model=AccountTokens)
async def login(body: AccountLogin, request: Request):
    redis, ip = get_redis(), client_ip(request) or "?"
    email = body.email.lower()
    keys = (f"afail:{email}", f"aip:{ip}")
    if int(await redis.get(keys[0]) or 0) >= MAX_FAILS or int(await redis.get(keys[1]) or 0) >= MAX_FAILS * 4:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Wait 15 minutes and try again.")
    async with PlatformSession() as s:
        acc = (await s.execute(select(PartnerAccount).where(PartnerAccount.email == email, PartnerAccount.is_active.is_(True)))).scalar_one_or_none()
        ok = verify_password(acc.password_hash if acc else DUMMY_HASH, body.password) and acc is not None
        if not ok:
            pipe = redis.pipeline()
            for k in keys:
                pipe.incr(k); pipe.expire(k, WINDOW)
            await pipe.execute()
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That email or password is not right.")
        await redis.delete(keys[0])
        acc.last_login_at = datetime.now(timezone.utc)
        await s.commit()
        return await _issue(acc)


@router.post("/refresh", response_model=AccountTokens)
async def refresh(body: AccountRefresh):
    try:
        claims = decode_token(body.refresh_token, "a_refresh")
        acc_id = UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "Invalid refresh token")
    if not await get_redis().getdel(f"arefresh:{claims['jti']}"):
        raise HTTPException(401, "Invalid refresh token")
    async with PlatformSession() as s:
        acc = (await s.execute(select(PartnerAccount).where(PartnerAccount.id == acc_id, PartnerAccount.is_active.is_(True)))).scalar_one_or_none()
        if acc is None:
            raise HTTPException(401, "Invalid refresh token")
        return await _issue(acc)


@router.post("/logout", status_code=204)
async def logout(body: AccountRefresh):
    try:
        await get_redis().delete(f"arefresh:{decode_token(body.refresh_token, 'a_refresh')['jti']}")
    except (jwt.PyJWTError, KeyError):
        pass


@router.get("/me", response_model=AccountOut)
async def me(ctx: AccountCtx = Depends(get_account_ctx)):
    return ctx.account


@router.patch("/me", response_model=AccountOut)
async def update_me(body: AccountUpdate, ctx: AccountCtx = Depends(get_account_ctx)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ctx.account, k, v)
    return ctx.account


async def _mine(ctx: AccountCtx) -> list[dict]:
    rows = (await ctx.session.execute(text("""
        SELECT a.id, a.status, a.message, a.property_id, a.commission_type, a.commission_value, a.reject_reason, a.created_at, a.decided_at, a.partner_id,
               p.name AS property_name, p.slug AS property_slug, p.city, t.name AS agency, t.domain AS agency_domain, t.market_slug, t.market_status, pr.vanity_code
        FROM partner_applications a JOIN properties p ON p.id = a.property_id JOIN tenants t ON t.id = a.tenant_id
        LEFT JOIN partners pr ON pr.id = a.partner_id
        WHERE a.account_id = :a ORDER BY a.created_at DESC"""), {"a": ctx.account.id})).mappings().all()
    return [dict(r) for r in rows]


async def _applications(ctx: AccountCtx) -> list[ApplicationOut]:
    out = []
    for r in await _mine(ctx):
        link = f"https://{r['agency_domain']}/go/{r['vanity_code']}/{r['property_slug']}" if r["status"] == "APPROVED" and r["vanity_code"] else None   # straight to the approved property
        mlink = f"https://{settings.market_host}/go/{r['vanity_code']}/{r['property_slug']}" if link and r["market_slug"] and r["market_status"] == "APPROVED" else None
        out.append(ApplicationOut(**{k: v for k, v in r.items() if k not in ("partner_id", "vanity_code", "market_slug", "market_status", "property_slug")}, short_link=link, market_link=mlink))
    return out


@router.get("/applications", response_model=list[ApplicationOut])
async def my_applications(ctx: AccountCtx = Depends(get_account_ctx)):
    return await _applications(ctx)


async def _properties(ctx: AccountCtx, q, kind, limit_, offset, exclude=None) -> dict:
    data = await directory.open_properties(exclude_tenant=exclude, q=q, kind=kind, limit=limit_, offset=offset)
    mine = {str(r["property_id"]): r["status"] for r in await _mine(ctx)}
    for it in data["items"]:
        it["application"] = mine.get(str(it["id"]))
        it.pop("agreement", None)
    return data


@router.get("/properties", summary="Properties open to partners, with my application status")
async def properties(q: str | None = Query(None, max_length=80), kind: str | None = Query(None, max_length=12),
                     limit_: int = Query(40, alias="limit", ge=1, le=100), offset: int = Query(0, ge=0), ctx: AccountCtx = Depends(get_account_ctx)):
    return await _properties(ctx, q, kind, limit_, offset)


@router.post("/applications", response_model=ApplicationOut, status_code=201, summary="Apply to sell one property")
async def apply(body: ApplyBody, request: Request, ctx: AccountCtx = Depends(get_account_ctx)):
    await limit(request, "hubapply", 40, 3600)
    return await _apply(body, ctx)


async def _apply(body: ApplyBody, ctx: AccountCtx) -> ApplicationOut:
    s, acc = ctx.session, ctx.account
    prop = (await s.execute(text("""SELECT p.id, p.tenant_id, p.name, p.city, t.name AS agency, t.domain AS agency_domain FROM properties p JOIN tenants t ON t.id = p.tenant_id
        WHERE p.id = :p AND t.status = 'ACTIVE' AND p.is_active AND p.open_to_partners AND NOT p.is_rate_card AND NOT p.market_hidden"""), {"p": body.property_id})).mappings().first()
    if prop is None:
        raise HTTPException(422, "This property is not open to partners.")
    existing = (await s.execute(select(PartnerApplication).where(PartnerApplication.account_id == acc.id, PartnerApplication.property_id == body.property_id))).scalar_one_or_none()
    snapshot = {"name": acc.name, "email": acc.email, "phone": acc.phone, "company": acc.company, "about": acc.about, "joined": acc.created_at.date().isoformat()}
    if existing:
        if existing.status in ("PENDING", "APPROVED"):
            raise HTTPException(409, "You have already applied for this property." if existing.status == "PENDING" else "You already sell this property.")
        existing.status, existing.message, existing.applicant_json = "PENDING", body.message, snapshot      # re-apply after rejection or withdrawal
        existing.reject_reason, existing.decided_at = None, None
        app_ = existing
    else:
        app_ = PartnerApplication(account_id=acc.id, tenant_id=prop["tenant_id"], property_id=prop["id"], message=body.message, applicant_json=snapshot)
        s.add(app_)
    await s.flush()
    return ApplicationOut(id=app_.id, status=app_.status, message=app_.message, property_id=prop["id"], property_name=prop["name"], city=prop["city"],
                          agency=prop["agency"], agency_domain=prop["agency_domain"], created_at=app_.created_at)


@router.delete("/applications/{app_id}", status_code=204, summary="Withdraw a pending application")
async def withdraw(app_id: UUID, ctx: AccountCtx = Depends(get_account_ctx)):
    await _withdraw(app_id, ctx)


async def _withdraw(app_id: UUID, ctx: AccountCtx) -> None:
    a = (await ctx.session.execute(select(PartnerApplication).where(PartnerApplication.id == app_id, PartnerApplication.account_id == ctx.account.id))).scalar_one_or_none()
    if a is None:
        raise HTTPException(404, "Application not found")
    if a.status != "PENDING":
        raise HTTPException(409, "Only a waiting application can be withdrawn.")
    a.status = "WITHDRAWN"
