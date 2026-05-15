from __future__ import annotations

from calories.food.product_nutrition import estimate_product_backed_food_item
from calories.models import FoodComponent


async def estimate_brand_item(item: str) -> FoodComponent:
    return await estimate_product_backed_food_item(
        item,
        source="brand",
        portion_mode="singular",
    )
