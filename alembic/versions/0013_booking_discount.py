"""Discount given by staff when a room booking is made

Revision ID: 0013
Revises: 0012
"""
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE bookings
      ADD COLUMN IF NOT EXISTS discount_amount numeric(12,2) NOT NULL DEFAULT 0,
      ADD COLUMN IF NOT EXISTS discount_note varchar(200)""")


def downgrade() -> None:
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS discount_note")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS discount_amount")
