"""Service requests: website packages, extra modules and the mobile app

Revision ID: 0020
Revises: 0019
"""
from alembic import op

from app.models.services import ServiceRequest

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

ME = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _grant(role: str, privs: str) -> None:
    op.execute(f"""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN GRANT {privs} ON service_requests TO {role}; END IF; END $$;""")


def upgrade() -> None:
    ServiceRequest.__table__.create(op.get_bind(), checkfirst=True)
    op.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_tenant ON service_requests (tenant_id, created_at DESC)")
    op.execute("ALTER TABLE service_requests ENABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON service_requests")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON service_requests")
    op.execute(f"CREATE POLICY tenant_isolation ON service_requests USING (tenant_id = {ME}) WITH CHECK (tenant_id = {ME})")
    _grant("propsaas_app", "SELECT, INSERT, UPDATE")
    _grant("propsaas_system", "SELECT, INSERT, UPDATE")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS service_requests")
