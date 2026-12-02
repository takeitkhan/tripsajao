"""Authentication for the partner hub (B2B partner accounts). Own token types: an account token never opens a business route."""
from dataclasses import dataclass
from typing import AsyncIterator
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.core.db import PlatformSession
from app.core.security import decode_token
from app.models import PartnerAccount

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AccountCtx:
    session: object
    account: PartnerAccount


async def get_account_ctx(bearer: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> AsyncIterator[AccountCtx]:
    unauth = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing credentials", headers={"WWW-Authenticate": "Bearer"})
    if not bearer:
        raise unauth
    try:
        claims = decode_token(bearer.credentials, "a_access")
        account_id = UUID(claims["sub"])
        if claims.get("principal") != "partner_account":
            raise ValueError
    except (jwt.PyJWTError, ValueError):
        raise unauth
    session = PlatformSession()
    try:
        account = (await session.execute(select(PartnerAccount).where(PartnerAccount.id == account_id, PartnerAccount.is_active.is_(True)))).scalar_one_or_none()
        if account is None:
            raise unauth
        yield AccountCtx(session=session, account=account)
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
    finally:
        await session.close()
