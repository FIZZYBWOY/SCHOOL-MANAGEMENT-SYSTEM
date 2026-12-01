from datetime import datetime
from typing import Optional, Any
from uuid import UUID
from pydantic import BaseModel, Field

from app.models.grading_scheme import GradingSchemeType
from app.models.class_ import LevelCategory


class GradingSchemeBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    scheme_type: GradingSchemeType
    level_category: LevelCategory
    rules: dict[str, Any] = Field(..., description="JSONB grading rules")
    is_default: bool = False
    is_active: bool = True


class GradingSchemeCreate(GradingSchemeBase):
    pass


class GradingSchemeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    scheme_type: Optional[GradingSchemeType] = None
    level_category: Optional[LevelCategory] = None
    rules: Optional[dict[str, Any]] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class GradingSchemeResponse(GradingSchemeBase):
    id: UUID
    tenant_id: UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class GradingSchemeListResponse(BaseModel):
    grading_schemes: list[GradingSchemeResponse]
    total: int


class GradingSchemeDefaultRequest(BaseModel):
    scheme_type: GradingSchemeType
    level_category: LevelCategory