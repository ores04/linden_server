from typing import Literal

from pydantic import BaseModel, Field

from calories.workout.checkin_extraction_agent import CheckinExtractionResult
from calories.workout.models import SessionType
from calories.workout.training_extraction_agent import TrainingExtractionResult


class ProcessNoteRequest(BaseModel):
    """Deprecated legacy request model.

    Use ProcessNotePipelineInputModel from calories.process_note.models for new
    code. Remove this once POST /calories/process-note is retired.
    """
    text: str
    previous_text: str | None = None
    user_weight_kg: float | None = None
    user_age: int | None = None
    user_sex: Literal["male", "female"] | None = None
    user_height_cm: float | None = None
    lthr: float | None = None


class FoodComponent(BaseModel):
    """Per-food-item breakdown from parallel sub-agents."""
    item: str
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str
    source: Literal["singular", "compound", "restaurant", "brand", "inferred"]
    carb_type: Literal["fast", "slow", "mixed"] = "mixed"
    fast_carb_flag: bool = False
    intra_session_flag: bool = False
    alcohol_units: float | None = None
    sodium_mg: float | None = None
    potassium_mg: float | None = None
    magnesium_mg: float | None = None


class LegacyFoodComponent(BaseModel):
    """Deprecated legacy component shape for POST /calories/process-note."""
    item: str
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str
    source: Literal["singular", "compound", "restaurant", "brand", "inferred"]
    carb_type: Literal["fast", "slow", "mixed"] = "mixed"
    fast_carb_flag: bool = False
    intra_session_flag: bool = False


class FoodNutriResponse(BaseModel):
    """Deprecated legacy food response model for POST /calories/process-note."""
    type: Literal["food"] = "food"
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str
    source: Literal["singular", "compound", "restaurant", "brand", "inferred", "mixed"]
    components: list[LegacyFoodComponent] | None = None


class WorkoutNutriResponse(BaseModel):
    """Deprecated legacy workout response model for POST /calories/process-note."""
    type: Literal["workout"] = "workout"
    kcal_min: int
    kcal_max: int
    method_used: Literal["hr", "volume", "met", "llm"]
    confidence: Literal["high", "medium", "low"]
    protein_g: int
    carbs_g: int
    recovery_reasoning: str
    clarification_needed: bool = False
    clarification_question: str | None = None
    tools_used: list[str] = Field(default_factory=list)
    z1_z2_minutes: float | None = None
    z3_minutes: float | None = None
    z4_z5_minutes: float | None = None
    session_type: SessionType | None = None
    training_extraction: TrainingExtractionResult | None = None
    checkin_extraction: CheckinExtractionResult | None = None


class WaterNutriResponse(BaseModel):
    """Deprecated legacy water response model for POST /calories/process-note."""
    type: Literal["water"] = "water"
    amount_ml: int
    reasoning: str
    source: Literal["direct", "estimated"]


class ComposedNutriResponse(BaseModel):
    """Deprecated top-level response returned by legacy process_note."""
    food: FoodNutriResponse | None = None
    workout: WorkoutNutriResponse | None = None
    water: WaterNutriResponse | None = None


# ── New internal shapes for parallel pipeline ──────────────────────────────────

class ParsedFoodItem(BaseModel):
    """A single food entry extracted by the intake agent, with carb and session metadata."""
    item: str
    carb_type: Literal["fast", "slow", "mixed"]
    fast_carb_flag: bool
    intra_session_flag: bool


class ParsedNote(BaseModel):
    """Output of the intake agent — categorised items before parallel dispatch."""
    restaurant_items: list[ParsedFoodItem]
    compound_items: list[ParsedFoodItem]
    singular_items: list[ParsedFoodItem]
    brand_items: list[ParsedFoodItem]
    water: list[str]
    workout: str | None
    edit_delta: str | None


class NormedEstimate(BaseModel):
    """Per-100g nutritional values for a food item."""
    calories_per_100g: float
    protein_per_100g: float
    fat_per_100g: float
    carbs_per_100g: float
    sodium_mg_per_100g: float | None
    potassium_mg_per_100g: float | None
    magnesium_mg_per_100g: float | None
    reasoning: str


class PortionEstimate(BaseModel):
    """Estimated serving size for a food item."""
    grams: float
    alcohol_units: float | None
    confidence: Literal["low", "medium", "high"]
    reasoning: str


class RestaurantExtract(BaseModel):
    """Structured nutrition for a branded/chain menu item extracted from search prose."""
    calories: int
    protein: float
    fat: float
    carbs: float
    alcohol_units: float | None
    sodium_mg: float | None
    potassium_mg: float | None
    magnesium_mg: float | None
    reasoning: str
    confidence: Literal["low", "medium", "high"]



class InferCaloriesResponse(BaseModel):
    """Used by infer_agent: can the new calorie count be inferred from the edit?"""
    can_infer: bool
    calories: int | None
    protein: float | None
    fat: float | None
    carbs: float | None
    reasoning: str


class DetermineWaterResponse(BaseModel):
    """Used by water_agent: how much water was consumed?"""
    amount_ml: int
    reasoning: str
    source: Literal["direct", "estimated"]
