"""browser-safe public key for ready-made websites

Revision ID: 0021
Revises: 0020
"""
from alembic import op
import sqlalchemy as sa

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("public_key", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_tenants_public_key", "tenants", ["public_key"])
    op.execute("""
        CREATE FUNCTION app_tenant_by_public_key(p_value text) RETURNS SETOF tenants
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
        AS $$ SELECT * FROM tenants WHERE public_key = p_value AND is_active $$""")
    op.execute("""
    DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_app') THEN
        REVOKE EXECUTE ON FUNCTION app_tenant_by_public_key(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app_tenant_by_public_key(text) TO propsaas_app;
        GRANT UPDATE (public_key) ON tenants TO propsaas_app;
      END IF;
    END $$""")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_tenant_by_public_key(text)")
    op.drop_constraint("uq_tenants_public_key", "tenants", type_="unique")
    op.drop_column("tenants", "public_key")
