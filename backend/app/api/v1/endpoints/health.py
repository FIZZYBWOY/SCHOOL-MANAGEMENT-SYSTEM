import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.schemas.health import HealthCheck, HealthResponse

router = APIRouter()


async def check_database(db: AsyncSession) -> HealthCheck:
    start = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        latency = (time.perf_counter() - start) * 1000
        return HealthCheck(
            service="postgresql",
            status="healthy",
            latency_ms=round(latency, 2),
        )
    except Exception as e:
        latency = (time.perf_counter() - start) * 1000
        return HealthCheck(
            service="postgresql",
            status="unhealthy",
            latency_ms=round(latency, 2),
            details=str(e),
        )


async def check_redis() -> HealthCheck:
    start = time.perf_counter()
    redis = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        await redis.ping()
        latency = (time.perf_counter() - start) * 1000
        return HealthCheck(
            service="redis",
            status="healthy",
            latency_ms=round(latency, 2),
        )
    except Exception as e:
        latency = (time.perf_counter() - start) * 1000
        return HealthCheck(
            service="redis",
            status="unhealthy",
            latency_ms=round(latency, 2),
            details=str(e),
        )
    finally:
        await redis.close()


@router.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """
    Health check endpoint that verifies database and Redis connectivity.
    """
    db_check = await check_database(db)
    redis_check = await check_redis()

    checks = [db_check, redis_check]
    overall_status = "healthy"
    if any(c.status == "unhealthy" for c in checks):
        overall_status = "unhealthy"
    elif any(c.status == "degraded" for c in checks):
        overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        checks=checks,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )