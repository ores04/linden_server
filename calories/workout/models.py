from typing import Literal

from pydantic import BaseModel

SessionType = Literal[
    "gym",
    "run",
    "bike",
    "swim",
    "hike",
    "row",
    "hyrox_race_simulation",
    "yoga",
    "sports",
    "rest",
    "mixed",
    "checkin",
    "other",
]


class SessionClassification(BaseModel):
    session_type: SessionType
    confidence: Literal["high", "medium", "low"]


class CalorieEstimate(BaseModel):
    kcal_min: int
    kcal_max: int
    method_used: Literal["hr", "volume", "met", "llm"]
    confidence: Literal["high", "medium", "low"]


class RecoveryDelta(BaseModel):
    protein_g: int
    recovery_carbs_g: int
    reasoning: str


class ParsedExercise(BaseModel):
    """Structured representation of a parsed workout description."""

    # Required
    activity: Literal["running", "weight_training"]
    modality: Literal["cardio", "resistance"]
    user_weight_kg: float
    user_age: int | None
    user_sex: Literal["male", "female"] | None
    user_height_cm: float | None

    # Optional exercise fields — may be absent depending on how the user described the workout
    duration_minutes: float | None = None
    distance_km: float | None = None
    pace_min_per_km: float | None = None
    intensity: Literal["zone1", "zone2", "zone3", "zone4", "zone5"] | None = None
    avg_hr: float | None = None
    exercise_name: str | None = None
    sets: int | None = None
    reps: int | None = None
    load_kg: float | None = None
    rest_seconds: int | None = None


class CalorieAndRecovery(BaseModel):
    calorie_estimate: CalorieEstimate
    recovery_delta: RecoveryDelta


class BucketTotal(BaseModel):
    muscle_load: float
    tendon_load: float
    exercise_count: int
    avg_rpe: float | None
    avg_confidence: float


class WorkoutAgentFinalResponse(BaseModel):
    """Structured output returned by the PydanticAI workout agent after tool use."""

    calorie_estimate: CalorieEstimate
    recovery_delta: RecoveryDelta
    clarification_needed: bool
    clarification_question: str | None = None
    z1_z2_minutes: float | None = None
    z3_minutes: float | None = None
    z4_z5_minutes: float | None = None
