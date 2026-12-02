"""Checks the Trip Sajao marketplace against a RUNNING stack: opt-in, approval, guest booking with only a name and a phone,
manual payment proof, the agency's check, the fee Trip Sajao earns, and the claim for it.
    PYTHONPATH=. python scripts/smoke_market.py --email root@platform.example --password '...'"""
import argparse
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx

TODAY = datetime.now(timezone.utc).date()
n = 0


def check(cond, msg, extra=None):
    global n
    if not cond:
        print("FAIL:", msg, extra if extra is not None else "")
        sys.exit(1)
    n += 1
    print("  ok ", msg)


def main(a):
    c = httpx.Client(base_url=a.base, timeout=60, follow_redirects=False)
    tag = uuid.uuid4().hex[:6]
    d = lambda k: (TODAY + timedelta(days=k)).isoformat()
    P = {"Authorization": "Bearer " + c.post("/api/v1/platform/auth/login", json={"email": a.email, "password": a.password}).json()["access_token"]}
    dom = f"mk-{tag}.example"
    r = c.post("/api/v1/platform/tenants", headers=P, json={"name": f"Market Agency {tag}", "domain": dom, "admin_name": "Owner", "admin_email": f"o@{dom}"})
    tid = r.json()["tenant"]["id"]
    t = c.post("/api/v1/auth/login", json={"tenant_domain": dom, "email": f"o@{dom}", "password": r.json()["temporary_password"]}).json()
    A = {"Authorization": "Bearer " + t["access_token"]}

    # inventory: one resort with two rooms and a priced event
    pid = c.post("/api/v1/properties", headers=A, json={"type": "RESORT", "name": f"Hill View {tag}", "slug": f"hill-{tag}", "location": "Sajek"}).json()["id"]
    units = []
    for nm in ("R1", "R2"):
        u = c.post(f"/api/v1/properties/{pid}/units", headers=A, json={"unit_name": nm, "type": "ROOM", "capacity": 2}).json()["id"]
        c.put(f"/api/v1/pricing/units/{u}", headers=A, json={"weekday_price": "1000.00", "weekend_price": "1000.00", "currency": "BDT"})
        units.append(u)
    ev = c.post("/api/v1/events", headers=A, json={"title": f"Bandarban trek {tag}", "starts_on": d(20), "ends_on": d(22), "price": "5000", "seats": 3, "status": "PUBLISHED",
                                                    "payment_methods": ["bKash"]}).json()

    # --- opt in and approval
    check(c.get(f"/api/v1/public/market/listings").json()["total"] >= 0, "the marketplace list needs no key")
    check(not any(i["name"].startswith(f"Hill View {tag}") for i in c.get("/api/v1/public/market/listings").json()["items"]), "an agency that never joined is not listed")
    check(c.get("/api/v1/market/me").status_code == 401, "the agency screen needs a sign-in")
    me = c.get("/api/v1/market/me", headers=A).json()
    check(me["status"] == "NONE" and me["dues"]["accrued"] == "0.00", "a new agency starts outside the marketplace")
    check(c.post("/api/v1/market/me/join", headers=A, json={"pay_info": "x"}).status_code == 422, "the agency must say where guests pay")
    j = c.post("/api/v1/market/me/join", headers=A, json={"blurb": "Hill stays", "pay_info": "bKash 01711000000 (personal)"})
    check(j.status_code == 200 and j.json()["status"] == "PENDING" and j.json()["slug"], "asking to join makes it pending", j.text)
    slug = j.json()["slug"]
    check(not any(i["name"].startswith(f"Hill View {tag}") for i in c.get("/api/v1/public/market/listings").json()["items"]), "a pending agency is still hidden")
    check(c.get(f"/api/v1/public/market/{slug}/properties/{pid}").status_code == 404, "a pending agency cannot be booked")
    check(c.post(f"/api/v1/platform/market/{tid}/status", json={"status": "APPROVED"}).status_code == 401, "approval needs the super admin")
    r = c.post(f"/api/v1/platform/market/{tid}/status", headers=P, json={"status": "APPROVED", "fee_percent": "10"})
    check(r.status_code == 200 and r.json()["market_status"] == "APPROVED" and r.json()["fee_percent"] == "10.00", "the super admin approves with a 10% fee", r.text)

    # --- browse
    L = c.get("/api/v1/public/market/listings").json()["items"]
    mine = [i for i in L if i["agency_slug"] == slug]
    check({i["type"] for i in mine} == {"property", "event"}, "the approved agency's property and event are listed", mine)
    check(not any(k in str(mine) for k in ("api_key", "secret", "tenant_id", "pay_info", "email")), "the listing leaks nothing private")
    check(c.get("/api/v1/public/market/listings", params={"kind": "resort", "q": "sajek"}).json()["total"] >= 1, "search by place works")
    check(all(i["type"] == "event" for i in c.get("/api/v1/public/market/listings", params={"kind": "events"}).json()["items"]), "the events filter shows only events")
    pd = c.get(f"/api/v1/public/market/{slug}/properties/{pid}").json()
    check(len(pd["units"]) == 2 and pd["units"][0]["weekday_price"] == "1000.00", "the property page shows rooms and prices")
    av = c.get(f"/api/v1/public/market/{slug}/properties/{pid}/availability", params={"check_in": d(30), "check_out": d(32), "guests": 2})
    check(av.status_code == 200 and len(av.json()) == 2 and av.json()[0]["total"] == "2000.00", "availability with the total", av.text)

    # --- a guest books a room with a name and a phone
    body = {"unit_id": units[0], "check_in": d(30), "check_out": d(32), "guests": 2, "name": "Rafi Ahmed", "phone": "01712345678"}
    check(c.post(f"/api/v1/public/market/{slug}/rooms/book", json={**body, "phone": "1"}).status_code == 422, "a real phone is needed")
    r = c.post(f"/api/v1/public/market/{slug}/rooms/book", json=body)
    h = r.json()
    check(r.status_code == 201 and h["token"] and h["booking_ref"].startswith("BK") and h["status"] == "HOLD" and h["total_amount"] == "2000.00" and h["pay_to"].startswith("bKash")
          and 1700 < h["seconds_left"] <= 1800, "step 1: the room is held for 30 minutes and the guest is told where to pay", r.text)
    ref, T = h["booking_ref"], {"X-Booking-Token": h["token"]}
    check(c.post(f"/api/v1/public/market/{slug}/rooms/book", json={**body, "name": "Someone Else"}).status_code == 409, "the same room and dates cannot be held twice")
    check(c.get(f"/api/v1/public/market/{slug}/rooms/{ref}").status_code == 404, "no token, no booking")
    check(c.get(f"/api/v1/public/market/{slug}/rooms/{ref}", headers={"X-Booking-Token": "wrong"}).status_code == 404, "a wrong token is refused")
    st = c.get(f"/api/v1/public/market/{slug}/rooms/{ref}", headers=T).json()
    check(st["status"] == "HOLD" and st["customer"]["phone"] == "01712345678" and "token" not in st, "the guest can see the booking with the token")
    check(c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/payment", headers=T, json={"method": "bKash", "amount": "1000"}).status_code == 422, "a payment needs a screenshot first")
    check(c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/proof", headers=T, files={"file": ("x.txt", b"hello", "text/plain")}).status_code in (415, 422), "a non-picture is refused")
    with open("/tmp/proof.png", "rb") as f:
        r = c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/proof", headers=T, files={"file": ("shot.png", f, "image/png")})
    check(r.status_code == 201 and r.json()["proofs"] == 1, "step 2: the screenshot is saved", r.text)
    check(c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/payment", headers=T, json={"method": "bKash", "amount": "500"}).status_code == 422, "less than the deposit is refused")
    check(c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/payment", headers=T, json={"method": "bKash", "amount": "9999"}).status_code == 422, "more than the total is refused")
    r = c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/payment", headers=T, json={"method": "bKash", "amount": "1000", "trx_id": "TX123", "sender": "01712345678"})
    check(r.status_code == 200 and r.json()["payment"]["status"] == "SUBMITTED" and r.json()["seconds_left"] is None, "step 3: the payment is sent for checking and the room stays reserved", r.text)
    check(c.post(f"/api/v1/public/market/{slug}/rooms/{ref}/payment", headers=T, json={"method": "bKash", "amount": "1000"}).status_code == 409, "a second claim waits for the first")

    # --- the agency checks it
    bl = c.get("/api/v1/bookings", headers=A, params={"status": "HOLD"}).json()["items"]
    row = next(b for b in bl if b["booking_ref"] == ref)
    check(row["source"] == "MARKETPLACE" and row["guest_payment"]["status"] == "SUBMITTED" and row["guest_payment"]["proofs"] and row["platform_fee_amount"] == "0.00",
          "the agency sees the marketplace booking with the guest's payment claim and no fee yet", row)
    r = c.post("/api/v1/bookings/confirm", headers=A, json={"booking_id": row["id"], "payment_mode": "PARTIAL", "amount": "1000.00", "payment_reference": "TX123", "gateway": "bKash"})
    check(r.status_code == 200 and r.json()["status"] == "CONFIRMED", "the agency confirms the money", r.text)
    row = c.get(f"/api/v1/bookings/{row['id']}", headers=A).json()
    check(row["platform_fee_amount"] == "100.00" and row["guest_payment"]["status"] == "VERIFIED", "the fee is 10% of the verified 1000", row)
    st = c.get(f"/api/v1/public/market/{slug}/rooms/{ref}", headers=T).json()
    check(st["status"] == "CONFIRMED" and st["paid_amount"] == "1000.00" and st["balance_due"] == "1000.00", "the guest sees it confirmed with the balance")

    # --- a second room: the agency rejects the payment, the guest tries again; and one that is cancelled earns nothing
    r = c.post(f"/api/v1/public/market/{slug}/rooms/book", json={**body, "unit_id": units[1]}).json()
    ref2, T2 = r["booking_ref"], {"X-Booking-Token": r["token"]}
    with open("/tmp/proof.png", "rb") as f:
        c.post(f"/api/v1/public/market/{slug}/rooms/{ref2}/proof", headers=T2, files={"file": ("shot.png", f, "image/png")})
    c.post(f"/api/v1/public/market/{slug}/rooms/{ref2}/payment", headers=T2, json={"method": "bKash", "amount": "2000", "trx_id": "BAD"})
    b2 = next(b for b in c.get("/api/v1/bookings", headers=A, params={"status": "HOLD"}).json()["items"] if b["booking_ref"] == ref2)
    check(c.post(f"/api/v1/market/bookings/{b2['id']}/reject-payment", headers=A, json={"reason": "No money received"}).status_code == 200, "the agency rejects a payment that never arrived")
    st = c.get(f"/api/v1/public/market/{slug}/rooms/{ref2}", headers=T2).json()
    check(st["payment"]["status"] == "REJECTED" and st["payment"]["reason"] == "No money received" and st["seconds_left"], "the guest is told why and gets time to try again")
    check(c.post(f"/api/v1/market/bookings/{b2['id']}/reject-payment", headers=A, json={"reason": "again"}).status_code == 409, "there is nothing left to reject")
    c.post(f"/api/v1/bookings/{b2['id']}/cancel", headers=A, json={"reason": "No payment"})
    check(c.get(f"/api/v1/bookings/{b2['id']}", headers=A).json()["platform_fee_amount"] == "0.00", "a cancelled booking earns no fee")

    # --- an event
    evs = c.get(f"/api/v1/public/market/{slug}/events/{ev['slug']}").json()
    check(evs["seats_left"] == 3 and evs["agency"].startswith("Market Agency"), "the event page shows the seats left")
    r = c.post(f"/api/v1/public/market/{slug}/events/{ev['slug']}/book", json={"seats": 2, "name": "Nadia Rahman", "phone": "01899999999"})
    eh = r.json()
    check(r.status_code == 201 and eh["total_amount"] == "10000.00" and eh["token"] and eh["pay_to"].startswith("bKash") and eh["seconds_left"] == 1800, "event seats are held for 30 minutes", r.text)
    eref, ET = eh["booking_ref"], {"X-Booking-Token": eh["token"]}
    check(c.post(f"/api/v1/public/market/{slug}/events/{ev['slug']}/book", json={"seats": 2, "name": "Late Guest", "phone": "01888888888"}).status_code == 409, "the seats cannot be oversold")
    check(c.get(f"/api/v1/public/market/{slug}/event-bookings/{eref}").status_code == 404, "an event booking also needs its token")
    with open("/tmp/proof.png", "rb") as f:
        check(c.post(f"/api/v1/public/market/{slug}/event-bookings/{eref}/proof", headers=ET, files={"file": ("shot.png", f, "image/png")}).status_code == 201, "event proof uploaded")
    r = c.post(f"/api/v1/public/market/{slug}/event-bookings/{eref}/payment", headers=ET, json={"method": "bKash", "amount": "10000", "trx_id": "EV1"})
    check(r.status_code == 200 and r.json()["status"] == "PAYMENT_SUBMITTED", "event payment sent for checking", r.text)
    eb = next(b for b in c.get("/api/v1/event-bookings", headers=A).json()["items"] if b["booking_ref"] == eref)
    check(eb["source"] == "MARKETPLACE" and eb["platform_fee_amount"] == "0.00", "the agency sees the event booking, no fee yet")
    r = c.post(f"/api/v1/event-bookings/{eb['id']}/payments/{eb['payments_json'][0]['id']}/verify", headers=A, json={})
    check(r.status_code == 200 and r.json()["platform_fee_amount"] == "1000.00", "verified: the fee is 10% of 10000", r.text)

    # --- the money Trip Sajao is owed
    me = c.get("/api/v1/market/me", headers=A).json()
    check(me["dues"]["accrued"] == "1100.00" and me["dues"]["unclaimed"] == "1100.00" and me["dues"]["bookings"] == 2 and len(me["bookings"]) == 3, "the agency sees what it owes", me["dues"])
    check(c.get("/api/v1/market/me", headers={"Authorization": "Bearer nope"}).status_code == 401, "dues are private")
    ov = c.get("/api/v1/platform/market", headers=P).json()
    row = next(x for x in ov["items"] if x["id"] == tid)
    check(row["dues"]["unclaimed"] == "1100.00", "the super admin sees the same")
    check(c.post(f"/api/v1/platform/market/{tid}/claims", headers=P, json={"amount": "5000"}).status_code == 422, "cannot claim more than is owed")
    r = c.post(f"/api/v1/platform/market/{tid}/claims", headers=P, json={"amount": "600", "note": "First half"})
    check(r.status_code == 201 and r.json()["status"] == "OPEN", "a claim for 600 is raised", r.text)
    cid = r.json()["id"]
    me = c.get("/api/v1/market/me", headers=A).json()
    check(me["dues"]["unclaimed"] == "500.00" and me["dues"]["outstanding"] == "600.00" and me["claims"][0]["note"] == "First half", "the agency sees the claim and what is left")
    check(c.post(f"/api/v1/platform/market/claims/{cid}/paid", headers=P, json={"reference": "BKASH-9"}).json()["status"] == "PAID", "the claim is marked paid")
    check(c.post(f"/api/v1/platform/market/claims/{cid}/paid", headers=P, json={}).status_code == 409, "a claim is paid only once")
    r = c.post(f"/api/v1/platform/market/{tid}/claims", headers=P, json={})
    check(r.status_code == 201 and r.json()["amount"] == "500.00", "with no amount the claim is everything left", r.text)
    c.post(f"/api/v1/platform/market/claims/{r.json()['id']}/cancel", headers=P)
    me = c.get("/api/v1/market/me", headers=A).json()
    check(me["dues"]["paid"] == "600.00" and me["dues"]["outstanding"] == "0.00" and me["dues"]["unclaimed"] == "500.00", "a withdrawn claim makes the money claimable again", me["dues"])
    det = c.get(f"/api/v1/platform/market/{tid}", headers=P).json()
    check(len(det["claims"]) == 2 and len(det["bookings"]) == 3, "the detail shows claims and bookings")

    # --- suspend and leave
    c.post(f"/api/v1/platform/market/{tid}/status", headers=P, json={"status": "SUSPENDED"})
    check(c.get(f"/api/v1/public/market/{slug}/properties/{pid}").status_code == 404 and not any(i["agency_slug"] == slug for i in c.get("/api/v1/public/market/listings").json()["items"]),
          "a suspended agency disappears at once")
    check(c.post("/api/v1/market/me/join", headers=A, json={"pay_info": "bKash 01711000000"}).status_code == 409, "a suspended agency cannot re-list itself")
    c.post(f"/api/v1/platform/market/{tid}/status", headers=P, json={"status": "APPROVED"})
    check(c.post("/api/v1/market/me/leave", headers=A).json()["status"] == "NONE", "an agency can leave")
    check(c.get(f"/api/v1/public/market/{slug}/properties/{pid}").status_code == 404, "and then it cannot be booked")
    print(f"\n{n} checks passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8000")
    p.add_argument("--email", required=True)
    p.add_argument("--password", required=True)
    main(p.parse_args())
