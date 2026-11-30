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
    id: str
    tenant_id: str
    created_at: str

    model_config = {"from_attributes": True}