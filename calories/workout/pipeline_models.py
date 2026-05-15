from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from calories.workout.checkin_extraction_agent import CheckinExtractionResult
from calories.workout.models import SessionType
from calories.workout.training_extraction_agent import TrainingExtractionResult


class WorkoutPipelineInputModel(BaseModel):
    workout_text: str
    user_weight_kg: float | None = None
    user_age: int | None = None
    user_sex: Literal["male", "female"] | None = None
    user_height_cm: float | None = None
    lthr: float | None = None


class WorkoutPipelineOutputModel(BaseModel):
    type: Literal["workout"] = "workout"
    kcal_min: int
    kcal_max: int
    method_used: Literal["hr", "volume", "met", "llm"]
    confidence: Literal["high", "medium", "low"]
    protein_g: int
    recovery_carbs_g: int
    recovery_reasoning: str
    clarification_needed: bool = False
    clarification_question: str | None = None
    tools_used: list[str] = Field(default_factory=list)
    z1_z2_minutes: float | None = None
    z3_minutes: float | None = None
    z4_z5_minutes: float | None = None
    session_type: SessionType | None = None
    score_job_id: UUID | None = None
    training_extraction: TrainingExtractionResult | None = None
    checkin_extraction: CheckinExtractionResult | None = None
