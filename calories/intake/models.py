from pydantic import BaseModel

from calories.models import ParsedFoodItem


class IntakePipelineInputModel(BaseModel):
    text: str
    previous_text: str | None = None


class IntakePipelineOutputModel(BaseModel):
    restaurant_items: list[ParsedFoodItem]
    compound_items: list[ParsedFoodItem]
    singular_items: list[ParsedFoodItem]
    brand_items: list[ParsedFoodItem]
    water: list[str]
    workout: str | None
    edit_delta: str | None
