from typing import Literal

from pydantic import BaseModel

from calories.models import FoodComponent, ParsedFoodItem


class FoodItemPipelineInputModel(BaseModel):
    item: ParsedFoodItem
    pipeline: Literal["singular", "compound", "restaurant", "brand"]


class FoodItemPipelineOutputModel(FoodComponent):
    pass


class FoodPipelineInputModel(BaseModel):
    singular_items: list[ParsedFoodItem]
    compound_items: list[ParsedFoodItem]
    restaurant_items: list[ParsedFoodItem]
    brand_items: list[ParsedFoodItem]
    note_text: str | None = None


class FoodPipelineOutputModel(BaseModel):
    type: Literal["food"] = "food"
    calories: int
    protein: float
    fat: float
    carbs: float
    fast_carbs_g: float = 0.0
    slow_carbs_g: float = 0.0
    mixed_carbs_g: float = 0.0
    fast_carb_flag: bool = False
    intra_session_flag: bool = False
    alcohol_units: float | None = None
    alcohol_flag: bool = False
    sodium_mg: float | None = None
    potassium_mg: float | None = None
    magnesium_mg: float | None = None
    reasoning: str
    source: Literal["singular", "compound", "restaurant", "brand", "inferred", "mixed"]
    components: list[FoodItemPipelineOutputModel] | None = None
