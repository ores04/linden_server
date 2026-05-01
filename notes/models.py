from typing import Literal

from pydantic import BaseModel, Field


class VoiceNoteBlock(BaseModel):
    kind: Literal["food", "water", "workout", "body", "general"]
    text: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    needs_review: bool


class VoiceNoteResponse(BaseModel):
    transcript: str
    blocks: list[VoiceNoteBlock]
    discarded_text: str | None = None
    duration_seconds: int

