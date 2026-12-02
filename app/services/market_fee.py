"""Trip Sajao's fee on marketplace bookings: a percent of the money the agency has actually verified.
It grows as the agency confirms payments and drops back to zero if the booking is cancelled. Plain function, no I/O,
so room bookings and event bookings share it."""
from decimal import Decimal

from app.services.pricing import ZERO, q


def market_fee_sync(b, *, cancelled: bool = False) -> None:
    if getattr(b, "source", "DIRECT") != "MARKETPLACE":
        return
    if cancelled or b.total_amount <= 0:
        b.platform_fee_amount = ZERO
        return
    paid = min(Decimal(b.paid_amount), Decimal(b.total_amount))
    b.platform_fee_amount = q(paid * Decimal(b.platform_fee_percent) / Decimal(100))
