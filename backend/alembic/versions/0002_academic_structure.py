"""Academic structure: academic_years, terms, classes, students, guardians, student_guardians

Revision ID: 0002
Revises: 0001
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types
    op.execute("CREATE TYPE level_category_enum AS ENUM ('primary', 'cbc', 'o_level', 'a_level')")
    op.execute("CREATE TYPE gender_enum AS ENUM ('male', 'female', 'other')")
    op.execute("CREATE TYPE boarding_status_enum AS ENUM ('day', 'boarding')")
    op.execute("CREATE TYPE student_status_enum AS ENUM ('active', 'graduated', 'transferred', 'suspended')")

    # Create academic_years table
    op.create_table(
        "academic_years",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_academic_years_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_academic_years"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_academic_years_tenant_name"),
    )
    op.create_index("ix_academic_years_tenant_id", "academic_years", ["tenant_id"])
    op.create_index("ix_academic_years_is_current", "academic_years", ["is_current"])

    # Create terms table
    op.create_table(
        "terms",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("academic_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_terms_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["academic_year_id"], ["academic_years.id"], name="fk_terms_academic_year_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_terms"),
        sa.UniqueConstraint("tenant_id", "academic_year_id", "name", name="uq_terms_tenant_year_name"),
    )
    op.create_index("ix_terms_tenant_id", "terms", ["tenant_id"])
    op.create_index("ix_terms_academic_year_id", "terms", ["academic_year_id"])
    op.create_index("ix_terms_is_current", "terms", ["is_current"])

    # Create classes table
    op.create_table(
        "classes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("level_category", postgresql.ENUM(
            "primary", "cbc", "o_level", "a_level",
            name="level_category_enum", create_type=False
        ), nullable=False),
        sa.Column("stream", sa.String(length=50), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_classes_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_classes"),
        sa.UniqueConstraint("tenant_id", "name", "stream", name="uq_classes_tenant_name_stream"),
    )
    op.create_index("ix_classes_tenant_id", "classes", ["tenant_id"])
    op.create_index("ix_classes_level_category", "classes", ["level_category"])

    # Create students table
    op.create_table(
        "students",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("admission_number", sa.String(length=50), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("other_names", sa.String(length=200), nullable=True),
        sa.Column("gender", postgresql.ENUM(
            "male", "female", "other",
            name="gender_enum", create_type=False
        ), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column("boarding_status", postgresql.ENUM(
            "day", "boarding",
            name="boarding_status_enum", create_type=False
        ), nullable=False),
        sa.Column("class_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", postgresql.ENUM(
            "active", "graduated", "transferred", "suspended",
            name="student_status_enum", create_type=False
        ), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_students_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["class_id"], ["classes.id"], name="fk_students_class_id", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_students"),
        sa.UniqueConstraint("tenant_id", "admission_number", name="uq_students_tenant_admission"),
    )
    op.create_index("ix_students_tenant_id", "students", ["tenant_id"])
    op.create_index("ix_students_class_id", "students", ["class_id"])
    op.create_index("ix_students_status", "students", ["status"])
    op.create_index("ix_students_admission_number", "students", ["admission_number"])

    # Create guardians table
    op.create_table(
        "guardians",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("phone_number", sa.String(length=30), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("relationship_type", sa.String(length=100), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_guardians_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_guardians_user_id", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_guardians"),
        sa.UniqueConstraint("tenant_id", "phone_number", name="uq_guardians_tenant_phone"),
    )
    op.create_index("ix_guardians_tenant_id", "guardians", ["tenant_id"])
    op.create_index("ix_guardians_user_id", "guardians", ["user_id"])
    op.create_index("ix_guardians_phone_number", "guardians", ["phone_number"])

    # Create student_guardians table
    op.create_table(
        "student_guardians",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guardian_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_primary_contact", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_student_guardians_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"], name="fk_student_guardians_student_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["guardian_id"], ["guardians.id"], name="fk_student_guardians_guardian_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_student_guardians"),
        sa.UniqueConstraint("tenant_id", "student_id", "guardian_id", name="uq_student_guardians_tenant_student_guardian"),
    )
    op.create_index("ix_student_guardians_tenant_id", "student_guardians", ["tenant_id"])
    op.create_index("ix_student_guardians_student_id", "student_guardians", ["student_id"])
    op.create_index("ix_student_guardians_guardian_id", "student_guardians", ["guardian_id"])


def downgrade() -> None:
    op.drop_table("student_guardians")
    op.drop_table("guardians")
    op.drop_table("students")
    op.drop_table("classes")
    op.drop_table("terms")
    op.drop_table("academic_years")

    op.execute("DROP TYPE IF EXISTS student_status_enum")
    op.execute("DROP TYPE IF EXISTS boarding_status_enum")
    op.execute("DROP TYPE IF EXISTS gender_enum")
    op.execute("DROP TYPE IF EXISTS level_category_enum")