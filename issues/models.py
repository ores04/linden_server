from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

IssueSeverity = Literal["low", "medium", "high", "critical"]
IssueSource = Literal["mobile", "web", "dashboard", "api"]


class IssueCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    severity: IssueSeverity = "medium"
    source: IssueSource = "mobile"
    app_version: str | None = Field(default=None, max_length=80)
    platform: str | None = Field(default=None, max_length=80)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IssueResponse(BaseModel):
    id: str
    url: str | None = None
    title: str
    description: str | None = None
    status: str | None = None
    severity: str | None = None
    source: str | None = None
    user_id: str | None = None
    user_email: str | None = None
    app_version: str | None = None
    platform: str | None = None
    created_time: datetime | None = None
    last_edited_time: datetime | None = None


class PublicIssueResponse(BaseModel):
    id: str
    url: str | None = None
    title: str
    description: str | None = None
    status: str | None = None
    severity: str | None = None
    source: str | None = None
    app_version: str | None = None
    platform: str | None = None
    created_time: datetime | None = None
    last_edited_time: datetime | None = None


class IssueListResponse(BaseModel):
    issues: list[IssueResponse]
    has_more: bool = False
    next_cursor: str | None = None


class PublicIssueListResponse(BaseModel):
    issues: list[PublicIssueResponse]
    has_more: bool = False
    next_cursor: str | None = None
