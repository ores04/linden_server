from typing import Literal

from pydantic import BaseModel


class ProcessNoteRequest(BaseModel):
    text: str
    previous_text: str | None = None


class ProcessNoteResponse(BaseModel):
    calories: int
    reasoning: str
    source: Literal["direct", "inferred", "search"]


# Internal shapes — used to validate structured JSON returned by LLMs

class InferCaloriesResponse(BaseModel):
    """Gemini's answer to: can the new calorie count be inferred from the edit?"""
    can_infer: bool
    calories: int | None
    reasoning: str


class DetermineCaloriesResponse(BaseModel):
    """Gemini's answer to: can calories be determined directly, or is a search needed?"""
    can_determine: bool
    calories: int | None
    reasoning: str
    search_query: str | None


class ExtractCaloriesResponse(BaseModel):
    """Gemini's answer after receiving Perplexity's search result."""
    calories: int
    reasoning: str
