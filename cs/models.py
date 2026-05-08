from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

JobStatus = Literal["pending", "processing", "complete", "failed"]


@dataclass(frozen=True)
class ScreenshotImage:
    index: int
    filename: str | None
    content_type: str
    data: bytes


class JobCreateResponse(BaseModel):
    job_id: UUID
    status: Literal["pending"] = "pending"


class JobStatusResponse(BaseModel):
    job_id: UUID
    status: JobStatus
    screen_count: int
    processed_count: int
    error_message: str | None = None


class ReactFlowPosition(BaseModel):
    x: int = 0
    y: int = 0


class ReactFlowNode(BaseModel):
    id: str
    position: ReactFlowPosition = Field(default_factory=ReactFlowPosition)
    data: dict[str, Any]
    type: str | None = None
    style: dict[str, Any] | None = None


class ReactFlowEdge(BaseModel):
    id: str
    source: str
    target: str
    data: dict[str, Any] = Field(default_factory=dict)
    label: str | None = None
    style: dict[str, Any] = Field(default_factory=dict)
    animated: bool | None = None


class JobGraphResponse(BaseModel):
    nodes: list[ReactFlowNode]
    edges: list[ReactFlowEdge]
