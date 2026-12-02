"""make a database built from scratch end with exactly the same permissions as one upgraded step by step

Migration 0001 creates every table from the current models and grants broadly, so on a brand-new database some later
tightening steps were skipped. This brings both paths to the same, strict end state. Safe to run on any database.

Revision ID: 0022
Revises: 0021
"""
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

# (role, privileges, tables)
REVOKES = [
    ("propsaas_app", "UPDATE, DELETE", "acct_entries, acct_lines, channel_ledger, channel_settlement_items"),   # books are append-only
    ("propsaas_app", "DELETE", "channel_settlements"),
    ("propsaas_app", "DELETE", "service_requests"),
    ("propsaas_app", "INSERT, DELETE", "partner_applications"),           # businesses only answer applications; the hub creates them
    ("propsaas_app", "ALL", "partner_accounts"),                           # hub accounts hold password hashes: system role only
    ("propsaas_system", "UPDATE", "acct_entries, acct_lines, channel_ledger, channel_settlement_items, platform_audit"),
]
PLATFORM_ONLY = ["market_claims", "platform_audit", "support_sessions"]    # never read by tenant code: no tenant policy needed


def upgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_app') THEN""" + "\n".join(
        f"        REVOKE {p} ON {t} FROM {r};" for r, p, t in REVOKES if r == "propsaas_app") + """
      END IF;
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_system') THEN""" + "\n".join(
        f"        REVOKE {p} ON {t} FROM {r};" for r, p, t in REVOKES if r == "propsaas_system") + """
      END IF;
    END $$""")
    for t in PLATFORM_ONLY:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")

    # A reseller must be able to clear the property grants of its own (ended/declined) agreement when it asks again.
    ME = "(NULLIF(current_setting('app.tenant_id', true), ''))::uuid"
    for pol in ("either_side_read", "owner_writes", "either_side"):
        op.execute(f"DROP POLICY IF EXISTS {pol} ON channel_agreement_properties")
    op.execute(f"CREATE POLICY either_side ON channel_agreement_properties USING (supplier_tenant_id = {ME} OR reseller_tenant_id = {ME}) "
               f"WITH CHECK (supplier_tenant_id = {ME})")


def downgrade() -> None:
    pass
