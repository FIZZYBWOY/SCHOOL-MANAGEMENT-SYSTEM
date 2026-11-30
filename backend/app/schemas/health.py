from pydantic import BaseModel, Field
from typing import Literal


class HealthCheck(BaseModel):
    service: str
    status: Literal["healthy", "unhealthy"]
    latency_ms: float | None = None
    details: str | None = None


class HealthResponse(BaseModel):
    status: Literal["healthy", "degraded", "unhealthy"]
    checks: list[HealthCheck]
    timestamp: str