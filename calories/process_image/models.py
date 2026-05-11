from pydantic import BaseModel


class FoodItem(BaseModel):
    name: str
    size: str | None  # quantity of this ingredient (e.g. "200g", "2 eggs"); null if unknown


class ProcessImageResponse(BaseModel):
    is_recipe: bool
    portion_size: str | None  # recipe serving size (e.g. "1 muffin", "makes 12"); always null for food photos
    items: list[FoodItem]
