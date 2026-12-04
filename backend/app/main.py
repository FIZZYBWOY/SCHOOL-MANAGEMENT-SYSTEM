from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.endpoints import (
    academic_year,
    admin,
    assessment,
    auth,
    class_,
    fee_structure,
    grading_scheme,
    guardian,
    health,
    invoice,
    ledger,
    mark,
    notification,
    parent,
    payment_webhook,
    report_card,
    student,
    subject,
    sync,
    term,
)
from app.core.config import settings
from app.core.database import close_db, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    yield
    # Shutdown
    await close_db()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="School Management System API",
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
api_prefix = settings.API_V1_PREFIX
app.include_router(health.router, prefix=api_prefix)
app.include_router(auth.router, prefix=api_prefix)
app.include_router(academic_year.router, prefix=api_prefix)
app.include_router(term.router, prefix=api_prefix)
app.include_router(class_.router, prefix=api_prefix)
app.include_router(student.router, prefix=api_prefix)
app.include_router(guardian.router, prefix=api_prefix)
app.include_router(fee_structure.router, prefix=api_prefix)
app.include_router(invoice.router, prefix=api_prefix)
app.include_router(ledger.router, prefix=api_prefix)
app.include_router(payment_webhook.router, prefix=api_prefix)
app.include_router(subject.router, prefix=api_prefix, tags=["subjects"])
app.include_router(grading_scheme.router, prefix=api_prefix, tags=["grading-schemes"])
app.include_router(assessment.router, prefix=api_prefix, tags=["assessments"])
app.include_router(mark.router, prefix=api_prefix, tags=["marks"])
app.include_router(report_card.router, prefix=api_prefix, tags=["report-cards"])
app.include_router(notification.router, prefix=api_prefix, tags=["notifications"])
app.include_router(sync.router, prefix=api_prefix, tags=["sync"])
app.include_router(parent.router, prefix=api_prefix)
app.include_router(admin.router, prefix=api_prefix)


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs" if settings.DEBUG else "disabled",
    }