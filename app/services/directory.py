"""The partner directory: every property its owner has opened to partners, across all businesses, with what a seller needs to decide."""
from uuid import UUID

from sqlalchemy import text

from app.core.db import PlatformSession

BADGE_AT = 20


def _photo(meta: dict) -> str | None:
    for m in (meta or {}).get("media") or []:
        if m.get("url") and m.get("type", "photo") != "video":
            return m["url"]
    return None


async def open_properties(*, exclude_tenant: UUID | None = None, q: str | None = None, kind: str | None = None, limit: int = 40, offset: int = 0, viewer_tenant: UUID | None = None) -> dict:
    like = f"%{q.strip().lower()}%" if q and q.strip() else None
    args = {"ex": str(exclude_tenant) if exclude_tenant else None, "like": like, "ty": kind.upper() if kind else None, "lim": limit, "off": offset, "viewer": str(viewer_tenant) if viewer_tenant else None}
    where = """t.status = 'ACTIVE' AND p.is_active AND p.open_to_partners AND NOT p.is_rate_card AND NOT p.market_hidden
               AND (CAST(:ex AS uuid) IS NULL OR p.tenant_id <> CAST(:ex AS uuid)) AND (CAST(:ty AS text) IS NULL OR p.type = :ty)
               AND (CAST(:like AS text) IS NULL OR lower(p.name || ' ' || coalesce(p.location, '') || ' ' || coalesce(p.city, '') || ' ' || t.name) LIKE :like)"""
    async with PlatformSession() as s:
        total = (await s.execute(text(f"SELECT count(*) FROM properties p JOIN tenants t ON t.id = p.tenant_id WHERE {where}"), args)).scalar_one()
        rows = (await s.execute(text(f"""
            SELECT p.id, p.tenant_id, p.name, p.type, p.city, p.country, p.location, p.getting_there, p.verified, p.metadata, t.name AS agency, t.domain AS agency_domain,
                   coalesce(t.settings_json->'company'->>'currency', 'BDT') AS currency,
                   (SELECT coalesce(json_agg(json_build_object('name', u.unit_name, 'type', u.type, 'capacity', u.capacity, 'weekday_price', r.weekday_price, 'weekend_price', r.weekend_price)
                                             ORDER BY u.unit_name), '[]'::json)
                      FROM units u LEFT JOIN pricing_rules r ON r.unit_id = u.id AND r.tenant_id = u.tenant_id WHERE u.property_id = p.id AND u.is_active) AS units,
                   (SELECT round(avg(rating)::numeric, 1) FROM reviews v WHERE v.property_id = p.id AND v.status = 'PUBLISHED') AS rating,
                   (SELECT count(*) FROM reviews v WHERE v.property_id = p.id AND v.status = 'PUBLISHED') AS reviews,
                   (SELECT status FROM channel_agreements a WHERE a.supplier_tenant_id = p.tenant_id AND a.reseller_tenant_id = CAST(:viewer AS uuid)) AS agreement
            FROM properties p JOIN tenants t ON t.id = p.tenant_id WHERE {where} ORDER BY t.name, p.name LIMIT :lim OFFSET :off"""), args)).mappings().all()
    items = []
    for r in rows:
        units = [{"name": u["name"], "type": str(u["type"]).lower(), "capacity": u["capacity"], "weekday_price": None if u["weekday_price"] is None else str(u["weekday_price"]),
                  "weekend_price": None if u["weekend_price"] is None else str(u["weekend_price"])} for u in (r["units"] or [])]
        items.append({"id": str(r["id"]), "tenant_id": str(r["tenant_id"]), "agency": r["agency"], "agency_domain": r["agency_domain"], "name": r["name"], "type": r["type"].lower(),
                      "city": r["city"], "country": r["country"], "location": r["location"], "getting_there": r["getting_there"], "verified": r["verified"], "image": _photo(r["metadata"]),
                      "currency": r["currency"], "units": units, "rating": None if r["rating"] is None else float(r["rating"]), "reviews": r["reviews"], "reviewed_badge": r["reviews"] >= BADGE_AT,
                      "agreement": r["agreement"]})
    return {"total": total, "items": items}
