from pydantic import BaseModel


class FoodItem(BaseModel):
    name: str
    size: str | None  # quantity of this ingredient (e.g. "200g", "2 eggs"); null if unknown


class ProcessImageResponse(BaseModel):
    is_recipe: bool
    portion_size: str | None  # how much of the meal the user consumed (e.g. "1 slice", "1 serving"); null if unknown
    items: list[FoodItem]
