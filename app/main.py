import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from fastapi.responses import JSONResponse

from app.api import media_files, public
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.db import engine
from app.core.redis import close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_redis()
    await engine.dispose()


app = FastAPI(
    title=settings.app_name, version="1.0.0", lifespan=lifespan,
    description=("Headless multi-tenant property management API.\n\n**Auth** - server-to-server: `X-API-KEY` + `X-API-SECRET`; "
                 "dashboards: `Authorization: Bearer <JWT>`. Money values are serialised as decimal strings."),
    openapi_tags=[{"name": n} for n in ("auth", "properties", "dashboard", "pricing", "bookings", "partners",
                                        "payouts", "cms", "media", "reports", "channel", "affiliate", "docs")],
)

_OPEN = ("/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/logout", "/api/v1/auth/support-exchange",
         "/api/v1/platform/auth/login", "/api/v1/platform/auth/refresh", "/api/v1/platform/auth/logout", "/api/v1/public/",
         "/api/v1/partner-hub/signup", "/api/v1/partner-hub/login", "/api/v1/partner-hub/refresh", "/api/v1/partner-hub/logout")


@app.middleware("http")
async def tenant_guard(request, call_next):
    """Fail fast (before touching the DB) when an /api/v1 request carries no credentials at all.
    Real verification + RLS binding happen in `core.deps.get_ctx`."""
    path = request.url.path
    if (path.startswith("/api/v1/") and not path.startswith(_OPEN) and request.method != "OPTIONS"
            and not (request.headers.get("x-api-key") or request.headers.get("authorization"))):
        return JSONResponse({"detail": "Missing credentials"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.headers.get("x-request-id") or uuid.uuid4().hex
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])



class PublicKeyCORS(BaseHTTPMiddleware):
    """Ready-made websites run on the business's own domain, so the browser needs a CORS answer for that domain.
    Only calls made with the browser-safe key (web_...) get one; whether the website address is allowed is checked at sign-in (deps._origin_ok)."""
    async def dispatch(self, request, call_next):
        origin = request.headers.get("origin")
        if not origin or not request.url.path.startswith("/api/v1/"):
            return await call_next(request)
        asked = request.headers.get("access-control-request-headers", "").lower()
        preflight = request.method == "OPTIONS" and "x-api-key" in asked and "authorization" not in asked
        web = (request.headers.get("x-api-key") or "").startswith("web_") and not request.headers.get("x-api-secret")
        if not (preflight or web):
            return await call_next(request)
        headers = {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
        if preflight:
            return Response(status_code=204, headers={**headers, "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                                                      "Access-Control-Allow-Headers": "x-api-key, content-type, x-booking-token", "Access-Control-Max-Age": "600"})
        response = await call_next(request)
        response.headers.update(headers)
        return response


app.add_middleware(PublicKeyCORS)
app.include_router(api_router)
app.include_router(public.router)
app.include_router(media_files.router)


@app.get("/", include_in_schema=False)
async def root():
    return {"service": settings.app_name, "docs": "/docs", "status": "ok"}


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok"}
