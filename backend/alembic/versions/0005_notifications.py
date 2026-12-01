"""Notification templates and logs

Revision ID: 0005
Revises: 0004
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TYPE notification_event_type_enum AS ENUM "
        "('payment_received', 'fee_reminder', 'report_card_published')"
    )
    op.execute("CREATE TYPE notification_channel_enum AS ENUM ('sms', 'in_app')")
    op.execute(
        "CREATE TYPE notification_provider_enum AS ENUM "
        "('africastalking', 'mtn_sms', 'airtel_sms', 'mock')"
    )
    op.execute("CREATE TYPE notification_status_enum AS ENUM ('queued', 'sent', 'failed')")

    op.create_table(
        "notification_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "event_type",
            postgresql.ENUM(
                "payment_received",
                "fee_reminder",
                "report_card_published",
                name="notification_event_type_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "channel",
            postgresql.ENUM(
                "sms",
                "in_app",
                name="notification_channel_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="sms",
        ),
        sa.Column("body_template", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_notification_templates_tenant_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_templates"),
        sa.UniqueConstraint(
            "tenant_id",
            "event_type",
            "channel",
            name="uq_notification_templates_tenant_event_channel",
        ),
    )
    op.create_index(
        "ix_notification_templates_tenant_id", "notification_templates", ["tenant_id"]
    )
    op.create_index(
        "ix_notification_templates_event_type", "notification_templates", ["event_type"]
    )

    op.create_table(
        "notification_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("guardian_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("recipient_phone", sa.String(length=30), nullable=False),
        sa.Column(
            "event_type",
            postgresql.ENUM(
                "payment_received",
                "fee_reminder",
                "report_card_published",
                name="notification_event_type_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "channel",
            postgresql.ENUM(
                "sms",
                "in_app",
                name="notification_channel_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="sms",
        ),
        sa.Column("message_body", sa.Text(), nullable=False),
        sa.Column(
            "provider",
            postgresql.ENUM(
                "africastalking",
                "mtn_sms",
                "airtel_sms",
                "mock",
                name="notification_provider_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="mock",
        ),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "queued",
                "sent",
                "failed",
                name="notification_status_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="queued",
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_notification_logs_tenant_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name="fk_notification_logs_student_id",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["guardian_id"],
            ["guardians.id"],
            name="fk_notification_logs_guardian_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_logs"),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_notification_logs_tenant_idempotency",
        ),
    )
    op.create_index("ix_notification_logs_tenant_id", "notification_logs", ["tenant_id"])
    op.create_index("ix_notification_logs_student_id", "notification_logs", ["student_id"])
    op.create_index("ix_notification_logs_guardian_id", "notification_logs", ["guardian_id"])
    op.create_index("ix_notification_logs_event_type", "notification_logs", ["event_type"])
    op.create_index("ix_notification_logs_status", "notification_logs", ["status"])


def downgrade() -> None:
    op.drop_table("notification_logs")
    op.drop_table("notification_templates")

    op.execute("DROP TYPE IF EXISTS notification_status_enum")
    op.execute("DROP TYPE IF EXISTS notification_provider_enum")
    op.execute("DROP TYPE IF EXISTS notification_channel_enum")
    op.execute("DROP TYPE IF EXISTS notification_event_type_enum")
