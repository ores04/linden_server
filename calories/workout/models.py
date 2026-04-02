from typing import Literal

from pydantic import BaseModel


class WorkoutAgentFinalResponse(BaseModel):
    """Final structured answer from the workout sub-LLM after tool use."""
    calories_burned: int
    reasoning: str
    source: Literal["calculated", "estimated"]
    exercise_type: str
    duration_minutes: int | None = None
