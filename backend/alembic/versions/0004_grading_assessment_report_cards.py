"""Grading schemes, assessments, marks, and report cards

Revision ID: 0004
Revises: 0003
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types
    op.execute("CREATE TYPE assessment_type_enum AS ENUM ('continuous', 'midterm', 'endterm', 'mock', 'project', 'practical')")
    op.execute("CREATE TYPE grading_scheme_type_enum AS ENUM ('uneb_cbc', 'uneb_o_level', 'uneb_a_level', 'custom_percentage', 'custom_points')")
    op.execute("CREATE TYPE report_card_status_enum AS ENUM ('draft', 'generated', 'published', 'archived')")

    # Create subjects table
    op.create_table(
        "subjects",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("level_category", postgresql.ENUM(
            "primary", "cbc", "o_level", "a_level",
            name="level_category_enum", create_type=False
        ), nullable=False),
        sa.Column("is_core", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_subjects_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subjects"),
        sa.UniqueConstraint("tenant_id", "code", "level_category", name="uq_subjects_tenant_code_level"),
        sa.UniqueConstraint("tenant_id", "name", "level_category", name="uq_subjects_tenant_name_level"),
    )
    op.create_index("ix_subjects_tenant_id", "subjects", ["tenant_id"])
    op.create_index("ix_subjects_level_category", "subjects", ["level_category"])

    # Create grading_schemes table
    op.create_table(
        "grading_schemes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("scheme_type", postgresql.ENUM(
            "uneb_cbc", "uneb_o_level", "uneb_a_level", "custom_percentage", "custom_points",
            name="grading_scheme_type_enum", create_type=False
        ), nullable=False),
        sa.Column("level_category", postgresql.ENUM(
            "primary", "cbc", "o_level", "a_level",
            name="level_category_enum", create_type=False
        ), nullable=False),
        sa.Column("rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_grading_schemes_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_grading_schemes"),
        sa.UniqueConstraint("tenant_id", "name", "level_category", name="uq_grading_schemes_tenant_name_level"),
    )
    op.create_index("ix_grading_schemes_tenant_id", "grading_schemes", ["tenant_id"])
    op.create_index("ix_grading_schemes_level_category", "grading_schemes", ["level_category"])
    op.create_index("ix_grading_schemes_scheme_type", "grading_schemes", ["scheme_type"])
    op.create_index("ix_grading_schemes_is_default", "grading_schemes", ["is_default"])

    # Create assessment_types table (customizable per tenant)
    op.create_table(
        "assessment_types",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("weight", sa.Numeric(5, 2), nullable=False, server_default="1.00"),
        sa.Column("is_exam", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_assessment_types_tenant_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_assessment_types"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_assessment_types_tenant_code"),
    )
    op.create_index("ix_assessment_types_tenant_id", "assessment_types", ["tenant_id"])

    # Create assessments table (specific assessment instances)
    op.create_table(
        "assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("academic_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("term_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("class_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_type_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("max_marks", sa.Numeric(6, 2), nullable=False, server_default="100.00"),
        sa.Column("assessment_date", sa.Date(), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_assessments_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["academic_year_id"], ["academic_years.id"], name="fk_assessments_academic_year_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["term_id"], ["terms.id"], name="fk_assessments_term_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["class_id"], ["classes.id"], name="fk_assessments_class_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"], ["subjects.id"], name="fk_assessments_subject_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["assessment_type_id"], ["assessment_types.id"], name="fk_assessments_assessment_type_id", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_assessments"),
    )
    op.create_index("ix_assessments_tenant_id", "assessments", ["tenant_id"])
    op.create_index("ix_assessments_academic_year_id", "assessments", ["academic_year_id"])
    op.create_index("ix_assessments_term_id", "assessments", ["term_id"])
    op.create_index("ix_assessments_class_id", "assessments", ["class_id"])
    op.create_index("ix_assessments_subject_id", "assessments", ["subject_id"])
    op.create_index("ix_assessments_assessment_type_id", "assessments", ["assessment_type_id"])
    op.create_index("ix_assessments_is_published", "assessments", ["is_published"])

    # Create marks table
    op.create_table(
        "marks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("marks_obtained", sa.Numeric(6, 2), nullable=True),
        sa.Column("grade", sa.String(length=10), nullable=True),
        sa.Column("grade_points", sa.Numeric(4, 2), nullable=True),
        sa.Column("competency_level", sa.String(length=50), nullable=True),
        sa.Column("teacher_comment", sa.Text(), nullable=True),
        sa.Column("client_mutation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("client_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_marks_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"], name="fk_marks_student_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"], ["assessments.id"], name="fk_marks_assessment_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_marks"),
        sa.UniqueConstraint("tenant_id", "student_id", "assessment_id", name="uq_marks_tenant_student_assessment"),
    )
    op.create_index("ix_marks_tenant_id", "marks", ["tenant_id"])
    op.create_index("ix_marks_student_id", "marks", ["student_id"])
    op.create_index("ix_marks_assessment_id", "marks", ["assessment_id"])
    op.create_index("ix_marks_client_mutation_id", "marks", ["client_mutation_id"])

    # Create report_cards table
    op.create_table(
        "report_cards",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("academic_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("term_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grading_scheme_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", postgresql.ENUM(
            "draft", "generated", "published", "archived",
            name="report_card_status_enum", create_type=False
        ), nullable=False, server_default="draft"),
        sa.Column("pdf_path", sa.String(length=500), nullable=True),
        sa.Column("qr_code_data", sa.String(length=500), nullable=True),
        sa.Column("verification_token", sa.String(length=100), nullable=True),
        sa.Column("class_rank", sa.Integer(), nullable=True),
        sa.Column("stream_rank", sa.Integer(), nullable=True),
        sa.Column("total_students_in_class", sa.Integer(), nullable=True),
        sa.Column("total_students_in_stream", sa.Integer(), nullable=True),
        sa.Column("mean_grade", sa.String(length=10), nullable=True),
        sa.Column("mean_points", sa.Numeric(4, 2), nullable=True),
        sa.Column("class_teacher_comment", sa.Text(), nullable=True),
        sa.Column("headteacher_comment", sa.Text(), nullable=True),
        sa.Column("next_term_begins", sa.Date(), nullable=True),
        sa.Column("school_reopens", sa.Date(), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_report_cards_tenant_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"], name="fk_report_cards_student_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["academic_year_id"], ["academic_years.id"], name="fk_report_cards_academic_year_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["term_id"], ["terms.id"], name="fk_report_cards_term_id", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["grading_scheme_id"], ["grading_schemes.id"], name="fk_report_cards_grading_scheme_id", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_report_cards"),
        sa.UniqueConstraint("tenant_id", "student_id", "academic_year_id", "term_id", name="uq_report_cards_tenant_student_year_term"),
    )
    op.create_index("ix_report_cards_tenant_id", "report_cards", ["tenant_id"])
    op.create_index("ix_report_cards_student_id", "report_cards", ["student_id"])
    op.create_index("ix_report_cards_academic_year_id", "report_cards", ["academic_year_id"])
    op.create_index("ix_report_cards_term_id", "report_cards", ["term_id"])
    op.create_index("ix_report_cards_status", "report_cards", ["status"])
    op.create_index("ix_report_cards_verification_token", "report_cards", ["verification_token"])

    # Create report_card_subjects table (subject breakdown on report card)
    op.create_table(
        "report_card_subjects",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("report_card_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("continuous_marks", sa.Numeric(6, 2), nullable=True),
        sa.Column("exam_marks", sa.Numeric(6, 2), nullable=True),
        sa.Column("total_marks", sa.Numeric(6, 2), nullable=True),
        sa.Column("grade", sa.String(length=10), nullable=True),
        sa.Column("grade_points", sa.Numeric(4, 2), nullable=True),
        sa.Column("competency_level", sa.String(length=50), nullable=True),
        sa.Column("subject_teacher_comment", sa.Text(), nullable=True),
        sa.Column("subject_position", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["report_card_id"], ["report_cards.id"], name="fk_report_card_subjects_report_card_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"], ["subjects.id"], name="fk_report_card_subjects_subject_id", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_report_card_subjects"),
        sa.UniqueConstraint("report_card_id", "subject_id", name="uq_report_card_subjects_card_subject"),
    )
    op.create_index("ix_report_card_subjects_report_card_id", "report_card_subjects", ["report_card_id"])
    op.create_index("ix_report_card_subjects_subject_id", "report_card_subjects", ["subject_id"])


def downgrade() -> None:
    op.drop_table("report_card_subjects")
    op.drop_table("report_cards")
    op.drop_table("marks")
    op.drop_table("assessments")
    op.drop_table("assessment_types")
    op.drop_table("grading_schemes")
    op.drop_table("subjects")

    op.execute("DROP TYPE IF EXISTS report_card_status_enum")
    op.execute("DROP TYPE IF EXISTS grading_scheme_type_enum")
    op.execute("DROP TYPE IF EXISTS assessment_type_enum")