"""accounting: chart of accounts, journal, expenses, refunds, invoices, VAT snapshot

Revision ID: 0014
Revises: 0013
"""
from alembic import op

from app.models.accounting import Account, DocCounter, Document, Expense, JournalEntry, JournalLine, Refund

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

ME = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLES = [Account, JournalEntry, JournalLine, Expense, Refund, Document, DocCounter]
APPEND_ONLY = {"acct_entries", "acct_lines"}


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("ALTER TABLE bookings ADD COLUMN IF NOT EXISTS vat_percent numeric(5,2) NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE event_bookings ADD COLUMN IF NOT EXISTS vat_percent numeric(5,2) NOT NULL DEFAULT 0")
    for m in TABLES:
        m.__table__.create(bind, checkfirst=True)
        t = m.__tablename__
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"CREATE POLICY tenant_isolation ON {t} USING (tenant_id = {ME}) WITH CHECK (tenant_id = {ME})")
        rights = "SELECT, INSERT" if t in APPEND_ONLY else "SELECT, INSERT, UPDATE, DELETE"
        op.execute(f"""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_app') THEN
            GRANT {rights} ON {t} TO propsaas_app;
          END IF;
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'propsaas_system') THEN
            GRANT {rights} ON {t} TO propsaas_system;
          END IF;
        END $$;""")
    # every journal entry must balance, checked when the transaction commits
    op.execute("""
    CREATE OR REPLACE FUNCTION acct_check_balance() RETURNS trigger AS $f$
    DECLARE d numeric; c numeric;
    BEGIN
      SELECT coalesce(sum(debit), 0), coalesce(sum(credit), 0) INTO d, c FROM acct_lines WHERE entry_id = NEW.entry_id;
      IF d <> c THEN
        RAISE EXCEPTION 'journal entry % does not balance (debit %, credit %)', NEW.entry_id, d, c;
      END IF;
      RETURN NULL;
    END $f$ LANGUAGE plpgsql""")
    op.execute("DROP TRIGGER IF EXISTS acct_lines_balanced ON acct_lines")
    op.execute("""CREATE CONSTRAINT TRIGGER acct_lines_balanced AFTER INSERT ON acct_lines
                  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION acct_check_balance()""")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS acct_lines_balanced ON acct_lines")
    op.execute("DROP FUNCTION IF EXISTS acct_check_balance()")
    for m in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {m.__tablename__} CASCADE")
    op.execute("ALTER TABLE event_bookings DROP COLUMN IF EXISTS vat_percent")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS vat_percent")
