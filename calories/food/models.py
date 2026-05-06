from typing import Literal

from pydantic import BaseModel

from calories.models import FoodComponent, ParsedFoodItem


class FoodItemPipelineInputModel(BaseModel):
    item: ParsedFoodItem
    pipeline: Literal["singular", "compound", "restaurant"]


class FoodItemPipelineOutputModel(FoodComponent):
    pass


class FoodPipelineInputModel(BaseModel):
    singular_items: list[ParsedFoodItem]
    compound_items: list[ParsedFoodItem]
    restaurant_items: list[ParsedFoodItem]
    brand_items: list[ParsedFoodItem]


class FoodPipelineOutputModel(BaseModel):
    type: Literal["food"] = "food"
    calories: int
    protein: float
    fat: float
    carbs: float
    reasoning: str
    source: Literal["singular", "compound", "restaurant", "brand", "inferred", "mixed"]
    components: list[FoodItemPipelineOutputModel] | None = None
