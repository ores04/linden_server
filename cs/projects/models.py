from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class ScreenResponse(BaseModel):
    id: UUID
    screen_id: str | None = None
    label: str | None = None
    screen_type: str | None = None
    platform: str | None = None
    screenshot_url: str | None = None
    archived: bool = False
    created_at: datetime


class ProjectCreateRequest(BaseModel):
    name: str
    subtitle: str | None = None
    accent: str | None = None


class ProjectResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime
    subtitle: str | None = None
    status: str | None = None
    screen_count: int = 0
    open_edge_count: int = 0
    accent: str | None = None
    thumbnail_screen_ids: list[str] | None = None
    last_job_id: UUID | None = None
    error_message: str | None = None


class ProjectMetricsResponse(BaseModel):
    id: UUID
    project_id: UUID
    period_start: datetime
    period_end: datetime
    screens_indexed: int = 0
    questions_answered: int = 0
    avg_answer_ms: int | None = None
    p95_answer_ms: int | None = None
    edges_total: int = 0
    open_edges: int = 0
    edges_resolved: int = 0
    flagged_answers: int = 0
    answer_success_rate: Decimal | None = None
    indexing_jobs_total: int = 0
    indexing_jobs_failed: int = 0
    avg_indexing_seconds: Decimal | None = None
    storage_bytes: int = 0
    upload_count: int = 0
    cost_cents: int = 0
    currency: str = "EUR"
    created_at: datetime
    updated_at: datetime
