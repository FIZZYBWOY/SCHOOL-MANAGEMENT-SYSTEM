from datetime import datetime
from typing import Optional
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, Field


class MarkBase(BaseModel):
    student_id: UUID
    assessment_id: UUID
    marks_obtained: Optional[Decimal] = Field(None, ge=0)
    grade: Optional[str] = Field(None, max_length=10)
    grade_points: Optional[Decimal] = Field(None, ge=0)
    competency_level: Optional[str] = Field(None, max_length=50)
    teacher_comment: Optional[str] = None


class MarkCreate(MarkBase):
    client_mutation_id: Optional[UUID] = None
    client_timestamp: Optional[datetime] = None


class MarkUpdate(BaseModel):
    marks_obtained: Optional[Decimal] = Field(None, ge=0)
    grade: Optional[str] = Field(None, max_length=10)
    grade_points: Optional[Decimal] = Field(None, ge=0)
    competency_level: Optional[str] = Field(None, max_length=50)
    teacher_comment: Optional[str] = None


class MarkResponse(MarkBase):
    id: UUID
    tenant_id: UUID
    client_mutation_id: Optional[UUID] = None
    client_timestamp: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    # Nested relationships
    student_admission_number: Optional[str] = None
    student_name: Optional[str] = None
    assessment_name: Optional[str] = None
    assessment_max_marks: Optional[Decimal] = None
    assessment_type: Optional[str] = None

    class Config:
        from_attributes = True


class MarkListResponse(BaseModel):
    marks: list[MarkResponse]
    total: int


class BulkMarkCreate(BaseModel):
    marks: list[MarkCreate]


class BulkMarkUpdate(BaseModel):
    marks: list[MarkUpdate]


class MarkEntryRequest(BaseModel):
    """For teacher mark entry - assessment_id is inferred from context"""
    student_id: UUID
    assessment_id: Optional[UUID] = None
    marks_obtained: Optional[Decimal] = Field(None, ge=0)
    grade: Optional[str] = Field(None, max_length=10)
    grade_points: Optional[Decimal] = Field(None, ge=0)
    competency_level: Optional[str] = Field(None, max_length=50)
    teacher_comment: Optional[str] = None
    client_mutation_id: Optional[UUID] = None
    client_timestamp: Optional[datetime] = None


class MarkEntryBatch(BaseModel):
    assessment_id: UUID
    marks: list[MarkEntryRequest]