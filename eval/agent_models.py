from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


AgentEvalStage = Literal["intake", "food", "water", "workout", "process_note_v2"]


class AgentEvalInput(BaseModel):
    stage: AgentEvalStage
    payload: dict[str, Any]


class AgentEvalOutput(BaseModel):
    stage: AgentEvalStage
    output: dict[str, Any]


class AgentEvalMetadata(BaseModel):
    tests: str
    expected_outcome: str
    required_fields: list[str] = Field(default_factory=list)
    notes: str = ""
