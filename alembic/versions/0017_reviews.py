"""Guest reviews by real purchasers

Revision ID: 0017
Revises: 0016
"""
from alembic import op

from app.models.reviews import Review

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

ME = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    bind = op.get_bind()
    t = Review.__tablename__
    Review.__table__.create(bind, checkfirst=True)
    op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
    op.execute(f"CREATE POLICY tenant_isolation ON {t} USING (tenant_id = {ME}) WITH CHECK (tenant_id = {ME})")
    for role in ("propsaas_app", "propsaas_system"):
        op.execute(f"""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN GRANT SELECT, INSERT, UPDATE, DELETE ON {t} TO {role}; END IF; END $$;""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS reviews")
