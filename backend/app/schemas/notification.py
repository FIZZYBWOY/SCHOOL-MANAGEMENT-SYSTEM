from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.notification import (
    NotificationChannel,
    NotificationEventType,
    NotificationProvider,
    NotificationStatus,
)


class NotificationTemplateBase(BaseModel):
    event_type: NotificationEventType
    channel: NotificationChannel = NotificationChannel.SMS
    body_template: str = Field(..., min_length=1, max_length=2000)
    is_active: bool = True


class NotificationTemplateCreate(NotificationTemplateBase):
    pass


class NotificationTemplateUpdate(BaseModel):
    body_template: Optional[str] = Field(None, min_length=1, max_length=2000)
    is_active: Optional[bool] = None


class NotificationTemplateResponse(NotificationTemplateBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    created_at: datetime


class NotificationTemplateListResponse(BaseModel):
    templates: list[NotificationTemplateResponse]
    total: int


class NotificationDispatchRequest(BaseModel):
    student_id: Optional[UUID] = None
    guardian_id: Optional[UUID] = None
    recipient_phone: Optional[str] = Field(None, min_length=5, max_length=30)
    event_type: NotificationEventType
    channel: NotificationChannel = NotificationChannel.SMS
    message_body: Optional[str] = Field(None, min_length=1, max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)
    provider: Optional[NotificationProvider] = None
    idempotency_key: str = Field(..., min_length=1, max_length=255)


class BulkFeeReminderRequest(BaseModel):
    student_ids: list[UUID] = Field(..., min_length=1)
    channel: NotificationChannel = NotificationChannel.SMS
    provider: Optional[NotificationProvider] = None
    idempotency_prefix: Optional[str] = Field(None, max_length=100)


class NotificationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    student_id: Optional[UUID] = None
    guardian_id: Optional[UUID] = None
    recipient_phone: str
    event_type: NotificationEventType
    channel: NotificationChannel
    message_body: str
    provider: NotificationProvider
    provider_message_id: Optional[str] = None
    idempotency_key: str
    status: NotificationStatus
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None
    created_at: datetime


class NotificationLogListResponse(BaseModel):
    logs: list[NotificationLogResponse]
    total: int
