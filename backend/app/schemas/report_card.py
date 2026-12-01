from datetime import date, datetime
from typing import Optional, Any
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, Field

from app.models.report_card import ReportCardStatus


class ReportCardSubjectBase(BaseModel):
    subject_id: UUID
    continuous_marks: Optional[Decimal] = Field(None, ge=0)
    exam_marks: Optional[Decimal] = Field(None, ge=0)
    total_marks: Optional[Decimal] = Field(None, ge=0)
    grade: Optional[str] = Field(None, max_length=10)
    grade_points: Optional[Decimal] = Field(None, ge=0)
    competency_level: Optional[str] = Field(None, max_length=50)
    subject_teacher_comment: Optional[str] = None
    subject_position: Optional[int] = Field(None, ge=1)


class ReportCardSubjectCreate(ReportCardSubjectBase):
    pass


class ReportCardSubjectResponse(ReportCardSubjectBase):
    id: UUID
    report_card_id: UUID
    created_at: datetime

    # Nested
    subject_name: Optional[str] = None
    subject_code: Optional[str] = None

    class Config:
        from_attributes = True


class ReportCardBase(BaseModel):
    student_id: UUID
    academic_year_id: UUID
    term_id: UUID
    grading_scheme_id: Optional[UUID] = None
    status: ReportCardStatus = ReportCardStatus.DRAFT
    class_teacher_comment: Optional[str] = None
    headteacher_comment: Optional[str] = None
    next_term_begins: Optional[date] = None
    school_reopens: Optional[date] = None


class ReportCardCreate(ReportCardBase):
    pass


class ReportCardUpdate(BaseModel):
    grading_scheme_id: Optional[UUID] = None
    status: Optional[ReportCardStatus] = None
    class_teacher_comment: Optional[str] = None
    headteacher_comment: Optional[str] = None
    next_term_begins: Optional[date] = None
    school_reopens: Optional[date] = None


class ReportCardGenerateRequest(BaseModel):
    academic_year_id: UUID
    term_id: UUID
    student_ids: list[UUID]
    grading_scheme_id: Optional[UUID] = None
    class_teacher_comment: Optional[str] = None
    headteacher_comment: Optional[str] = None
    next_term_begins: Optional[date] = None
    school_reopens: Optional[date] = None


class ReportCardPublishRequest(BaseModel):
    report_card_ids: list[UUID]


class ReportCardResponse(ReportCardBase):
    id: UUID
    tenant_id: UUID
    pdf_path: Optional[str] = None
    qr_code_data: Optional[str] = None
    verification_token: Optional[str] = None
    class_rank: Optional[int] = None
    stream_rank: Optional[int] = None
    total_students_in_class: Optional[int] = None
    total_students_in_stream: Optional[int] = None
    mean_grade: Optional[str] = None
    mean_points: Optional[Decimal] = None
    generated_at: Optional[datetime] = None
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    # Nested relationships
    student_admission_number: Optional[str] = None
    student_name: Optional[str] = None
    academic_year_name: Optional[str] = None
    term_name: Optional[str] = None
    grading_scheme_name: Optional[str] = None
    subjects: list[ReportCardSubjectResponse] = []

    class Config:
        from_attributes = True


class ReportCardListResponse(BaseModel):
    report_cards: list[ReportCardResponse]
    total: int


class ReportCardVerificationResponse(BaseModel):
    """Response for QR code verification"""
    valid: bool
    student_name: Optional[str] = None
    admission_number: Optional[str] = None
    academic_year: Optional[str] = None
    term: Optional[str] = None
    mean_grade: Optional[str] = None
    mean_points: Optional[Decimal] = None
    class_rank: Optional[int] = None
    verification_timestamp: datetime
    report_card_data: Optional[dict[str, Any]] = None