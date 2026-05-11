from pydantic import BaseModel


class FoodItem(BaseModel):
    name: str
    portion_size: str | None  # null for recipe-mode items


class ProcessImageResponse(BaseModel):
    is_recipe: bool
    items: list[FoodItem]
