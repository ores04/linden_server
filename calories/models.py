from typing import Annotated, Literal

from pydantic import BaseModel, Field


class ProcessNoteRequest(BaseModel):
    text: str
    previous_text: str | None = None
    user_weight_kg: float | None = None
    user_age: int | None = None
    user_sex: Literal["male", "female"] | None = None
    user_height_cm: float | None = None


class FoodComponent(BaseModel):
    """Per-food-item breakdown produced by the multiple_clearly_defined_foods tool."""
    item: str
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str


class FoodNutriResponse(BaseModel):
    type: Literal["food"] = "food"
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str
    source: Literal["direct", "inferred", "search", "recipe"]
    components: list[FoodComponent] | None = None


class WorkoutNutriResponse(BaseModel):
    type: Literal["workout"] = "workout"
    kcal_min: int
    kcal_max: int
    method_used: Literal["hr", "volume", "met"]
    confidence: Literal["high", "medium", "low"]
    protein_g: int
    carbs_g: int
    recovery_reasoning: str
    clarification_needed: bool = False
    clarification_question: str | None = None
    tools_used: list[str] = Field(default_factory=list)


class WaterNutriResponse(BaseModel):
    type: Literal["water"] = "water"
    amount_ml: int
    reasoning: str
    source: Literal["direct", "estimated"]


NutriResponse = Annotated[
    FoodNutriResponse | WorkoutNutriResponse | WaterNutriResponse,
    Field(discriminator="type"),
]


# Internal shapes — used to validate structured JSON returned by LLMs

class ClassifyResponse(BaseModel):
    """Gemini's answer to: is the note about food intake, physical exercise, or water intake?"""
    input_class: Literal["food", "workout", "water"]
    reasoning: str


class DetermineWaterResponse(BaseModel):
    """Gemini's answer to: how much water was consumed?"""
    amount_ml: int
    reasoning: str
    source: Literal["direct", "estimated"]


class InferCaloriesResponse(BaseModel):
    """Gemini's answer to: can the new calorie count be inferred from the edit?"""
    can_infer: bool
    calories: int | None
    protein: float | None
    fat: float | None
    carbs: float | None
    reasoning: str


class DetermineCaloriesResponse(BaseModel):
    """Gemini's answer to: can calories be determined directly, or is a search needed?"""
    can_determine: bool
    calories: int | None
    protein: float | None
    fat: float | None
    carbs: float | None
    reasoning: str
    search_query: str | None
    search_type: Literal["restaurant", "recipe"] | None = None
    portion_size: float = 1.0
    components: list[FoodComponent] | None = None


class ExtractCaloriesResponse(BaseModel):
    """Gemini's answer after receiving Perplexity's search result."""
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str


class _MultiFoodToolResult(BaseModel):
    """Internal: returned to the LLM after the multi-food tool runs."""
    total_calories: int
    total_protein: float
    total_fat: float
    total_carbs: float
    per_item_summary: str
