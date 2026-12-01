from datetime import date, datetime
from typing import Optional
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, Field

from app.models.assessment import AssessmentTypeEnum
from app.models.class_ import LevelCategory


class AssessmentTypeBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str = Field(..., min_length=1, max_length=20)
    weight: Decimal = Field(default=Decimal("1.00"), ge=0)
    is_exam: bool = False
    is_active: bool = True


class AssessmentTypeCreate(AssessmentTypeBase):
    pass


class AssessmentTypeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    code: Optional[str] = Field(None, min_length=1, max_length=20)
    weight: Optional[Decimal] = Field(None, ge=0)
    is_exam: Optional[bool] = None
    is_active: Optional[bool] = None


class AssessmentTypeResponse(AssessmentTypeBase):
    id: UUID
    tenant_id: UUID
    created_at: datetime

    class Config:
        from_attributes = True


class AssessmentBase(BaseModel):
    academic_year_id: UUID
    term_id: UUID
    class_id: UUID
    subject_id: UUID
    assessment_type_id: UUID
    name: str = Field(..., min_length=1, max_length=255)
    max_marks: Decimal = Field(default=Decimal("100.00"), gt=0)
    assessment_date: date


class AssessmentCreate(AssessmentBase):
    pass


class AssessmentUpdate(BaseModel):
    academic_year_id: Optional[UUID] = None
    term_id: Optional[UUID] = None
    class_id: Optional[UUID] = None
    subject_id: Optional[UUID] = None
    assessment_type_id: Optional[UUID] = None
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    max_marks: Optional[Decimal] = Field(None, gt=0)
    assessment_date: Optional[date] = None
    is_published: Optional[bool] = None


class AssessmentResponse(AssessmentBase):
    id: UUID
    tenant_id: UUID
    is_published: bool
    created_at: datetime
    updated_at: datetime

    # Nested relationships
    academic_year_name: Optional[str] = None
    term_name: Optional[str] = None
    class_name: Optional[str] = None
    subject_name: Optional[str] = None
    subject_code: Optional[str] = None
    assessment_type_name: Optional[str] = None
    assessment_type_code: Optional[str] = None
    assessment_type_weight: Optional[Decimal] = None
    assessment_type_is_exam: Optional[bool] = None

    class Config:
        from_attributes = True


class AssessmentListResponse(BaseModel):
    assessments: list[AssessmentResponse]
    total: int


class BulkAssessmentCreate(BaseModel):
    assessments: list[AssessmentCreate]


class AssessmentPublishRequest(BaseModel):
    assessment_ids: list[UUID]