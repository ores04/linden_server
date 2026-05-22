from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from calories.workout.score_models import (
    WORKOUT_SCORE_VERSION,
    WorkoutScoreBucketState,
)


class WorkoutLoadStateResponse(BaseModel):
    bucket_load_state: dict[str, WorkoutScoreBucketState]
    readiness: float
    confidence: float
    last_updated_at: datetime
    score_version: str = WORKOUT_SCORE_VERSION


class WorkoutScoreEventSummary(BaseModel):
    id: UUID
    workout_score_job_id: UUID | None = None
    created_at: datetime
    readiness_before: float | None = None
    readiness_after: float | None = None
    bucket_load_delta: dict[str, float] = Field(default_factory=dict)


class WorkoutScoreEventsResponse(BaseModel):
    events: list[WorkoutScoreEventSummary] = Field(default_factory=list)
