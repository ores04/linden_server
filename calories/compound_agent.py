from __future__ import annotations

from calories.food.product_nutrition import estimate_product_backed_food_item
from calories.models import FoodComponent


async def estimate_compound_item(item: str, note_text: str | None = None) -> FoodComponent:
    return await estimate_product_backed_food_item(
        item,
        source="compound",
        portion_mode="compound",
        note_text=note_text,
    )
