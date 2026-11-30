from pydantic import BaseModel, Field
from typing import Optional
import uuid


class CSVImportRowError(BaseModel):
    row_number: int
    field: str
    message: str
    value: Optional[str] = None


class CSVImportResult(BaseModel):
    total_rows: int
    successful: int
    failed: int
    skipped_duplicates: int
    errors: list[CSVImportRowError]
    created_students: list[uuid.UUID]