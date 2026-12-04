from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field
from typing import Optional

from app.models.class_ import LevelCategory


class ClassBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    level_category: LevelCategory
    stream: Optional[str] = Field(None, max_length=50)


class ClassCreate(ClassBase):
    pass


class ClassUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    level_category: Optional[LevelCategory] = None
    stream: Optional[str] = Field(None, max_length=50)


class ClassResponse(ClassBase):
    id: UUID
    tenant_id: UUID
    created_at: datetime

    model_config = {"from_attributes": True}