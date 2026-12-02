"""Rate-card properties: places not on Trip Sajao, kept only for a price sheet

Revision ID: 0016
Revises: 0015
"""
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE properties
      ADD COLUMN IF NOT EXISTS is_rate_card boolean NOT NULL DEFAULT false,
      ADD COLUMN IF NOT EXISTS rate_card_json jsonb NOT NULL DEFAULT '{}'::jsonb""")


def downgrade() -> None:
    op.execute("ALTER TABLE properties DROP COLUMN IF EXISTS rate_card_json, DROP COLUMN IF EXISTS is_rate_card")
