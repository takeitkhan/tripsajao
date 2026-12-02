"""Property city, country and directions; Trip Sajao verification sticker; marketplace hide switch; agency partner wording in account names

Revision ID: 0015
Revises: 0014
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE properties
      ADD COLUMN IF NOT EXISTS city varchar(120),
      ADD COLUMN IF NOT EXISTS country varchar(80),
      ADD COLUMN IF NOT EXISTS getting_there varchar(1200),
      ADD COLUMN IF NOT EXISTS verified varchar(12),
      ADD COLUMN IF NOT EXISTS verified_at timestamptz,
      ADD COLUMN IF NOT EXISTS verified_note varchar(300),
      ADD COLUMN IF NOT EXISTS market_hidden boolean NOT NULL DEFAULT false,
      ADD COLUMN IF NOT EXISTS market_hidden_reason varchar(300)""")
    op.execute("ALTER TABLE properties DROP CONSTRAINT IF EXISTS ck_properties_verified")
    op.execute("ALTER TABLE properties ADD CONSTRAINT ck_properties_verified CHECK (verified IS NULL OR verified IN ('TRIP_SAJAO','REFERRAL'))")
    op.execute("CREATE INDEX IF NOT EXISTS ix_properties_city ON properties (lower(city))")
    # Display names of the books follow the new wording
    op.execute("UPDATE acct_accounts SET name = replace(name, 'Reseller commissions', 'Agency Partner commissions') WHERE name LIKE '%Reseller commissions%'")


def downgrade() -> None:
    op.execute("ALTER TABLE properties DROP CONSTRAINT IF EXISTS ck_properties_verified")
    op.execute("DROP INDEX IF EXISTS ix_properties_city")
    for c in ("market_hidden_reason", "market_hidden", "verified_note", "verified_at", "verified", "getting_there", "country", "city"):
        op.execute(f"ALTER TABLE properties DROP COLUMN IF EXISTS {c}")
