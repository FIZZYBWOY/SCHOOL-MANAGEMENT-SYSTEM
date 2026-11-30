"""Fee structures, invoices, ledger entries, and payment webhooks

Revision ID: 0003
Revises: 0002
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types
    op.execute("CREATE TYPE invoice_status_enum AS ENUM ('unpaid', 'partially_paid', 'paid', 'void')")
    op.execute("CREATE TYPE ledger_entry_type_enum AS ENUM ('debit', 'credit')")
    op.execute("CREATE TYPE ledger_entry_source_enum AS ENUM ('invoice', 'payment', 'bursary', 'adjustment', 'reversal')")
    op.execute("CREATE TYPE payment_provider_enum AS ENUM ('mtn_momo', 'airtel_money', 'schoolpay', 'bank', 'manual')")
    op.execute("CREATE TYPE webhook_status_enum AS ENUM ('processed', 'duplicate', 'failed')")

    # Create fee_structures table
    op.create_table(
        "fee_structures",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("academic_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("term_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("class_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("boarding_status", sa.String(length=50), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_fee_structures_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["academic_year_id"], ["academic_years.id"], name="fk_fee_structures_academic_year_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["term_id"], ["terms.id"], name="fk_fee_structures_term_id", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["class_id"], ["classes.id"], name="fk_fee_structures_class_id", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_fee_structures"),
        sa.UniqueConstraint("tenant_id", "name", "academic_year_id", "term_id", "class_id", "boarding_status",
                            name="uq_fee_structures_tenant_name_year_term_class_boarding"),
    )
    op.create_index("ix_fee_structures_tenant_id", "fee_structures", ["tenant_id"])
    op.create_index("ix_fee_structures_academic_year_id", "fee_structures", ["academic_year_id"])
    op.create_index("ix_fee_structures_term_id", "fee_structures", ["term_id"])
    op.create_index("ix_fee_structures_class_id", "fee_structures", ["class_id"])

    # Create invoices table
    op.create_table(
        "invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fee_structure_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("invoice_number", sa.String(length=50), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", postgresql.ENUM(
            "unpaid", "partially_paid", "paid", "void",
            name="invoice_status_enum", create_type=False
        ), nullable=False, server_default="unpaid"),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_invoices_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"], name="fk_invoices_student_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["fee_structure_id"], ["fee_structures.id"], name="fk_invoices_fee_structure_id", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invoices"),
        sa.UniqueConstraint("tenant_id", "invoice_number", name="uq_invoices_tenant_invoice_number"),
    )
    op.create_index("ix_invoices_tenant_id", "invoices", ["tenant_id"])
    op.create_index("ix_invoices_student_id", "invoices", ["student_id"])
    op.create_index("ix_invoices_fee_structure_id", "invoices", ["fee_structure_id"])
    op.create_index("ix_invoices_invoice_number", "invoices", ["invoice_number"])
    op.create_index("ix_invoices_status", "invoices", ["status"])

    # Create ledger_entries table
    op.create_table(
        "ledger_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("entry_type", postgresql.ENUM(
            "debit", "credit",
            name="ledger_entry_type_enum", create_type=False
        ), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("source", postgresql.ENUM(
            "invoice", "payment", "bursary", "adjustment", "reversal",
            name="ledger_entry_source_enum", create_type=False
        ), nullable=False),
        sa.Column("reference_id", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_ledger_entries_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"], name="fk_ledger_entries_student_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"], ["invoices.id"], name="fk_ledger_entries_invoice_id", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], name="fk_ledger_entries_created_by_user_id", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ledger_entries"),
        sa.UniqueConstraint("tenant_id", "reference_id", name="uq_ledger_entries_tenant_reference_id"),
    )
    op.create_index("ix_ledger_entries_tenant_id", "ledger_entries", ["tenant_id"])
    op.create_index("ix_ledger_entries_student_id", "ledger_entries", ["student_id"])
    op.create_index("ix_ledger_entries_invoice_id", "ledger_entries", ["invoice_id"])
    op.create_index("ix_ledger_entries_entry_type", "ledger_entries", ["entry_type"])
    op.create_index("ix_ledger_entries_source", "ledger_entries", ["source"])
    op.create_index("ix_ledger_entries_reference_id", "ledger_entries", ["reference_id"])
    op.create_index("ix_ledger_entries_created_by_user_id", "ledger_entries", ["created_by_user_id"])
    op.create_index("ix_ledger_entries_created_at", "ledger_entries", ["created_at"])

    # Create payment_webhooks table
    op.create_table(
        "payment_webhooks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", postgresql.ENUM(
            "mtn_momo", "airtel_money", "schoolpay", "bank", "manual",
            name="payment_provider_enum", create_type=False
        ), nullable=False),
        sa.Column("external_tx_id", sa.String(length=100), nullable=False),
        sa.Column("student_admission_number", sa.String(length=50), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("payload", postgresql.JSONB, nullable=True),
        sa.Column("status", postgresql.ENUM(
            "processed", "duplicate", "failed",
            name="webhook_status_enum", create_type=False
        ), nullable=False, server_default="processed"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_payment_webhooks_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payment_webhooks"),
        sa.UniqueConstraint("tenant_id", "provider", "external_tx_id",
                            name="uq_payment_webhooks_tenant_provider_external_tx"),
    )
    op.create_index("ix_payment_webhooks_tenant_id", "payment_webhooks", ["tenant_id"])
    op.create_index("ix_payment_webhooks_provider", "payment_webhooks", ["provider"])
    op.create_index("ix_payment_webhooks_external_tx_id", "payment_webhooks", ["external_tx_id"])
    op.create_index("ix_payment_webhooks_student_admission_number", "payment_webhooks", ["student_admission_number"])
    op.create_index("ix_payment_webhooks_status", "payment_webhooks", ["status"])


def downgrade() -> None:
    op.drop_table("payment_webhooks")
    op.drop_table("ledger_entries")
    op.drop_table("invoices")
    op.drop_table("fee_structures")

    op.execute("DROP TYPE IF EXISTS webhook_status_enum")
    op.execute("DROP TYPE IF EXISTS payment_provider_enum")
    op.execute("DROP TYPE IF EXISTS ledger_entry_source_enum")
    op.execute("DROP TYPE IF EXISTS ledger_entry_type_enum")
    op.execute("DROP TYPE IF EXISTS invoice_status_enum")