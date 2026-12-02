"""B2B partner hub: accounts, applications per property, commission per property

Revision ID: 0019
Revises: 0018
"""
from alembic import op

from app.models.partners import PartnerAccount, PartnerApplication, PartnerProperty

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

ME = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _grant(tbl: str, role: str, privs: str) -> None:
    op.execute(f"""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN GRANT {privs} ON {tbl} TO {role}; END IF; END $$;""")


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("ALTER TABLE partners ADD COLUMN IF NOT EXISTS account_id uuid")
    for m in (PartnerAccount, PartnerApplication, PartnerProperty):
        m.__table__.create(bind, checkfirst=True)
    op.execute("CREATE INDEX IF NOT EXISTS ix_partner_apps_tenant ON partner_applications (tenant_id, status)")
    for t in ("partner_applications", "partner_properties"):
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"CREATE POLICY tenant_isolation ON {t} USING (tenant_id = {ME}) WITH CHECK (tenant_id = {ME})")
    _grant("partner_accounts", "propsaas_system", "SELECT, INSERT, UPDATE")          # the app role never sees accounts or password hashes
    _grant("partner_applications", "propsaas_system", "SELECT, INSERT, UPDATE, DELETE")
    _grant("partner_applications", "propsaas_app", "SELECT, UPDATE")                  # an owner reads and decides; only the hub creates
    _grant("partner_properties", "propsaas_system", "SELECT, INSERT, UPDATE, DELETE")
    _grant("partner_properties", "propsaas_app", "SELECT, INSERT, UPDATE, DELETE")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS partner_properties")
    op.execute("DROP TABLE IF EXISTS partner_applications")
    op.execute("DROP TABLE IF EXISTS partner_accounts")
    op.execute("ALTER TABLE partners DROP COLUMN IF EXISTS account_id")
