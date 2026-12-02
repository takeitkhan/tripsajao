"""Trip Sajao marketplace: agency opt-in, guest bookings without an account, platform fee and dues claims

Revision ID: 0012
Revises: 0011
"""
from alembic import op

from app.models.platform import MarketClaim

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE tenants
      ADD COLUMN IF NOT EXISTS market_status varchar(10) NOT NULL DEFAULT 'NONE',
      ADD COLUMN IF NOT EXISTS market_slug varchar(60) UNIQUE,
      ADD COLUMN IF NOT EXISTS market_fee_percent numeric(5,2) NOT NULL DEFAULT 10,
      ADD COLUMN IF NOT EXISTS market_blurb varchar(400),
      ADD COLUMN IF NOT EXISTS market_pay_info varchar(600),
      ADD COLUMN IF NOT EXISTS market_requested_at timestamptz""")
    op.execute("""ALTER TABLE bookings
      ADD COLUMN IF NOT EXISTS source varchar(12) NOT NULL DEFAULT 'DIRECT',
      ADD COLUMN IF NOT EXISTS guest_token_hash varchar(64),
      ADD COLUMN IF NOT EXISTS guest_payment_json jsonb,
      ADD COLUMN IF NOT EXISTS proofs_json jsonb NOT NULL DEFAULT '[]'::jsonb,
      ADD COLUMN IF NOT EXISTS platform_fee_percent numeric(5,2) NOT NULL DEFAULT 0,
      ADD COLUMN IF NOT EXISTS platform_fee_amount numeric(12,2) NOT NULL DEFAULT 0""")
    op.execute("""ALTER TABLE event_bookings
      ADD COLUMN IF NOT EXISTS source varchar(12) NOT NULL DEFAULT 'DIRECT',
      ADD COLUMN IF NOT EXISTS platform_fee_percent numeric(5,2) NOT NULL DEFAULT 0,
      ADD COLUMN IF NOT EXISTS platform_fee_amount numeric(12,2) NOT NULL DEFAULT 0""")
    op.execute("""CREATE INDEX IF NOT EXISTS ix_bookings_source ON bookings (tenant_id, source) WHERE source <> 'DIRECT'""")
    op.execute("""CREATE INDEX IF NOT EXISTS ix_event_bookings_source ON event_bookings (tenant_id, source) WHERE source <> 'DIRECT'""")
    MarketClaim.__table__.create(op.get_bind(), checkfirst=True)
    op.execute("""
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_app') THEN
        REVOKE ALL ON market_claims FROM propsaas_app;           -- tenant code never touches platform data
      END IF;
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_system') THEN
        GRANT SELECT, INSERT, UPDATE ON market_claims TO propsaas_system;
      END IF;
    END $$;""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS market_claims")
    op.execute("""ALTER TABLE event_bookings DROP COLUMN IF EXISTS source, DROP COLUMN IF EXISTS platform_fee_percent, DROP COLUMN IF EXISTS platform_fee_amount""")
    op.execute("""ALTER TABLE bookings DROP COLUMN IF EXISTS source, DROP COLUMN IF EXISTS guest_token_hash, DROP COLUMN IF EXISTS guest_payment_json,
      DROP COLUMN IF EXISTS proofs_json, DROP COLUMN IF EXISTS platform_fee_percent, DROP COLUMN IF EXISTS platform_fee_amount""")
    op.execute("""ALTER TABLE tenants DROP COLUMN IF EXISTS market_status, DROP COLUMN IF EXISTS market_slug, DROP COLUMN IF EXISTS market_fee_percent,
      DROP COLUMN IF EXISTS market_blurb, DROP COLUMN IF EXISTS market_pay_info, DROP COLUMN IF EXISTS market_requested_at""")
