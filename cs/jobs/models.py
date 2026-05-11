from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel
from uuid import UUID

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
