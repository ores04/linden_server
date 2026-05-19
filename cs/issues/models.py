from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

IssueSeverity = Literal["low", "medium", "high", "critical"]
IssueStatus = Literal["open", "in_progress", "resolved", "closed"]


class IssueReportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    severity: IssueSeverity = "medium"
    source: str | None = Field(default=None, max_length=80)
    app_version: str | None = Field(default=None, max_length=80)
    platform: str | None = Field(default=None, max_length=80)
    metadata: dict[str, Any] = Field(default_factory=dict)
    project_id: UUID | None = None


class IssueReportResponse(BaseModel):
    id: str
    reporter_id: str
    project_id: str | None = None
    title: str
    description: str | None = None
    severity: str
    source: str | None = None
    app_version: str | None = None
    platform: str | None = None
    metadata: dict[str, Any]
    status: str
    created_at: datetime
    updated_at: datetime
