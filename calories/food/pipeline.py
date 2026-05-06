from __future__ import annotations

import asyncio
from collections.abc import Awaitable

from fastapi import HTTPException

from calories.brand_agent import estimate_brand_item
from calories.compound_agent import estimate_compound_item
from calories.food.models import (
    FoodItemPipelineInputModel,
    FoodItemPipelineOutputModel,
    FoodPipelineInputModel,
    FoodPipelineOutputModel,
)
from calories.models import FoodComponent, ParsedFoodItem
from calories.restaurant_agent import estimate_restaurant_item
from calories.singular_agent import estimate_singular_item
from log_events import ErrorEvent, emit


def _with_intake_metadata(
    item_result: FoodComponent,
    parsed_item: ParsedFoodItem,
) -> FoodItemPipelineOutputModel:
    data = item_result.model_dump()
    data["carb_type"] = parsed_item.carb_type
    data["fast_carb_flag"] = parsed_item.fast_carb_flag
    data["intra_session_flag"] = parsed_item.intra_session_flag
    return FoodItemPipelineOutputModel.model_validate(data)


def _food_item_tasks(
    req: FoodPipelineInputModel,
) -> list[tuple[ParsedFoodItem, Awaitable[FoodComponent]]]:
    return [
        *[(item, estimate_singular_item(item.item)) for item in req.singular_items],
        *[(item, estimate_compound_item(item.item)) for item in req.compound_items],
        *[(item, estimate_restaurant_item(item.item)) for item in req.restaurant_items],
        *[(item, estimate_brand_item(item.item)) for item in req.brand_items],
    ]


async def run_food_pipeline(req: FoodPipelineInputModel) -> FoodPipelineOutputModel:
    tasks = _food_item_tasks(req)
    raw = await asyncio.gather(
        *(task for _, task in tasks),
        return_exceptions=True,
    )

    components: list[FoodItemPipelineOutputModel] = []
    for (parsed_item, _), item_result in zip(tasks, raw):
        if isinstance(item_result, Exception):
            emit(ErrorEvent(state="food_item", detail=str(item_result)))
            continue
        components.append(_with_intake_metadata(item_result, parsed_item))

    if not components:
        raise HTTPException(status_code=502, detail="All food item agents failed")

    total_calories = sum(c.calories for c in components)
    total_protein = round(sum(c.protein for c in components), 1)
    total_fat = round(sum(c.fat for c in components), 1)
    total_carbs = round(sum(c.carbs for c in components), 1)

    sources = {c.source for c in components}
    source = next(iter(sources)) if len(sources) == 1 else "mixed"
    reasoning = "; ".join(f"{c.item}: {c.calories} kcal" for c in components)

    return FoodPipelineOutputModel(
        calories=total_calories,
        protein=total_protein,
        fat=total_fat,
        carbs=total_carbs,
        reasoning=reasoning,
        source=source,
        components=components if len(components) > 1 else None,
    )
