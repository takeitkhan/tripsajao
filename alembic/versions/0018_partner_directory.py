"""Open-to-partners switch on properties; properties an agency partner asked for

Revision ID: 0018
Revises: 0017
"""
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE properties ADD COLUMN IF NOT EXISTS open_to_partners boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE channel_agreements ADD COLUMN IF NOT EXISTS requested_json jsonb NOT NULL DEFAULT '[]'::jsonb")
    op.execute("CREATE INDEX IF NOT EXISTS ix_properties_open ON properties (tenant_id) WHERE open_to_partners")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_properties_open")
    op.execute("ALTER TABLE channel_agreements DROP COLUMN IF EXISTS requested_json")
    op.execute("ALTER TABLE properties DROP COLUMN IF EXISTS open_to_partners")
