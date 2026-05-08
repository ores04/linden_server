from __future__ import annotations

import asyncio
from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import FoodComponent, NormedEstimate, PortionEstimate
from calories.prompts import build_normed_prompt, build_portion_prompt


def _scale_optional_per_100g(value: float | None, factor: float) -> float | None:
    return round(value * factor, 1) if value is not None else None


@lru_cache(maxsize=1)
def _normed_agent() -> Agent[None, NormedEstimate]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=NormedEstimate,
        name="calories.singular.normed",
        retries=2,
    )


@lru_cache(maxsize=1)
def _portion_agent() -> Agent[None, PortionEstimate]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=PortionEstimate,
        name="calories.singular.portion",
        retries=2,
    )


async def estimate_singular_item(item: str) -> FoodComponent:
    normed_msgs = build_normed_prompt(item)
    portion_msgs = build_portion_prompt(item)

    normed, portion = await asyncio.gather(
        run_agent(
            _normed_agent(),
            step="singular.normed",
            model_name=MODEL_GEMINI_FLASH_LITE,
            user_prompt=normed_msgs[1]["content"],
            instructions=normed_msgs[0]["content"],
        ),
        run_agent(
            _portion_agent(),
            step="singular.portion",
            model_name=MODEL_GEMINI_FLASH_LITE,
            user_prompt=portion_msgs[1]["content"],
            instructions=portion_msgs[0]["content"],
        ),
    )

    factor = portion.grams / 100.0
    return FoodComponent(
        item=item,
        calories=round(normed.calories_per_100g * factor),
        protein=round(normed.protein_per_100g * factor, 1),
        fat=round(normed.fat_per_100g * factor, 1),
        carbs=round(normed.carbs_per_100g * factor, 1),
        alcohol_units=portion.alcohol_units,
        sodium_mg=_scale_optional_per_100g(normed.sodium_mg_per_100g, factor),
        potassium_mg=_scale_optional_per_100g(normed.potassium_mg_per_100g, factor),
        magnesium_mg=_scale_optional_per_100g(normed.magnesium_mg_per_100g, factor),
        reasoning=f"{normed.reasoning}; {portion.reasoning}",
        source="singular",
    )
