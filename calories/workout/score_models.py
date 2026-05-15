from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

WorkoutScoreJobStatus = Literal["pending", "processing", "complete", "failed"]


class WorkoutScoreJobCreateResponse(BaseModel):
    job_id: UUID
    status: Literal["pending"] = "pending"


class WorkoutScoreJobStatusResponse(BaseModel):
    job_id: UUID
    status: WorkoutScoreJobStatus
    error_message: str | None = None
    result: dict[str, Any] | None = None


class MatchedExerciseScore(BaseModel):
    exercise_name: str
    exercise_id: str
    sets: float
    reps: float
    weight_kg: float
    rpe: float | None = None
    total_raw_load: float
    cns_modifier: float
    buckets: list[dict[str, Any]]


class SkippedExerciseScore(BaseModel):
    exercise_name: str
    reason: str


class WorkoutScoreResult(BaseModel):
    matched_exercises: list[MatchedExerciseScore]
    skipped_exercises: list[SkippedExerciseScore] = Field(default_factory=list)
    bucket_scores: dict[str, float]
    bucket_freshness: dict[str, float]
    cns_modifier: float
    readiness: float
    confidence: float
    ambiguity_flags: list[str] = Field(default_factory=list)
