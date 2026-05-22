from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

WorkoutScoreJobStatus = Literal["pending", "processing", "complete", "failed"]
WorkoutScoreBucketLabel = Literal["fresh", "moderate", "loaded", "fatigued"]
WORKOUT_SCORE_VERSION = "workout-score-v1"


class WorkoutScoreJobCreateResponse(BaseModel):
    job_id: UUID
    status: Literal["pending"] = "pending"


class WorkoutScoreJobStatusResponse(BaseModel):
    job_id: UUID
    status: WorkoutScoreJobStatus
    error_message: str | None = None
    result: "WorkoutScoreResult | None" = None


class MatchedBucketScore(BaseModel):
    bucket: str
    raw_load: float
    muscle_load: float
    tendon_load: float
    eccentric_coeff: float
    normalized_load_delta: float


class MatchedExerciseScore(BaseModel):
    exercise_name: str
    exercise_id: str
    sets: float
    reps: float
    weight_kg: float
    rpe: float | None = None
    total_raw_load: float
    total_adjusted_load: float
    relative_intensity: float | None = None
    intensity_modifier: float | None = None
    cns_modifier: float
    bucket_load_delta: dict[str, float]
    buckets: list[MatchedBucketScore]


class SkippedExerciseScore(BaseModel):
    exercise_name: str
    reason: str


class WorkoutScoreResult(BaseModel):
    matched_exercises: list[MatchedExerciseScore]
    skipped_exercises: list[SkippedExerciseScore] = Field(default_factory=list)
    bucket_load_delta: dict[str, float]
    bucket_load_state: dict[str, "WorkoutScoreBucketState"]
    raw_bucket_load: dict[str, float] = Field(default_factory=dict)
    cns_modifier: float
    readiness: float
    confidence: float
    ambiguity_flags: list[str] = Field(default_factory=list)
    generated_at: datetime
    score_version: str = WORKOUT_SCORE_VERSION


class WorkoutScoreBucketState(BaseModel):
    load: float
    freshness: float
    label: WorkoutScoreBucketLabel
    recovery_hours_estimate: float | None = None


WorkoutScoreResult.model_rebuild()
WorkoutScoreJobStatusResponse.model_rebuild()
