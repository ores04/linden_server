import logging
from datetime import datetime, timezone
from typing import Any, ClassVar, Literal

import logfire
from pydantic import BaseModel, Field


class LogEvent(BaseModel):
    ts: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    level: ClassVar[int] = logging.INFO


def emit(event: LogEvent) -> None:
    data = event.model_dump()
    data.pop("ts", None)
    event_name = data.pop("event")
    scalars = " ".join(str(v) for v in data.values() if v is not None and not isinstance(v, (dict, list)))
    msg = (event_name + " " + scalars).strip()
    if event.level >= logging.ERROR:
        logfire.error(msg, **data)
    else:
        logfire.info(msg, **data)


class StateTransitionEvent(LogEvent):
    event: Literal["state_transition"] = "state_transition"
    from_state: str | None
    to_state: str


class LLMCallEvent(LogEvent):
    event: Literal["llm_call"] = "llm_call"
    step: str
    model: str


class LLMResponseEvent(LogEvent):
    event: Literal["llm_response"] = "llm_response"
    step: str
    finish_reason: str


class ToolInvocationEvent(LogEvent):
    event: Literal["tool_invocation"] = "tool_invocation"
    tool_name: str
    args: dict


class ToolResultEvent(LogEvent):
    event: Literal["tool_result"] = "tool_result"
    tool_name: str
    result: dict


class ProductNutritionEvent(LogEvent):
    event: Literal["product_nutrition"] = "product_nutrition"
    stage: str
    outcome: str
    item: str | None = None
    detail: str | None = None
    source: str | None = None
    matched_code: str | None = None


class CSProjectGraphResponseEvent(LogEvent):
    event: Literal["cs_project_graph_response"] = "cs_project_graph_response"
    project_id: str
    user_id: str
    response: dict[str, Any]


class WorkoutAgentTurnEvent(LogEvent):
    event: Literal["workout_agent_turn"] = "workout_agent_turn"
    turn: int
    finish_reason: str


class WorkoutScoreJobEvent(LogEvent):
    event: Literal["workout_score_job"] = "workout_score_job"
    stage: str
    outcome: str
    job_id: str | None = None
    user_id: str | None = None
    detail: str | None = None


class FoodAgentResultEvent(LogEvent):
    event: Literal["food_agent_result"] = "food_agent_result"
    item: str
    source: str
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str


class ProductDbCandidatesEvent(LogEvent):
    event: Literal["product_db_candidates"] = "product_db_candidates"
    item: str
    count: int
    top_candidates: list[dict]


class ErrorEvent(LogEvent):
    level: ClassVar[int] = logging.ERROR
    event: Literal["pipeline_error"] = "pipeline_error"
    state: str
    detail: str
