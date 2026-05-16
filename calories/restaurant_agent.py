from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, MODEL_PERPLEXITY_SONAR, make_agent, run_agent
from calories.models import FoodComponent, RestaurantExtract
from calories.prompts import build_restaurant_extract_prompt, build_restaurant_search_prompt


@lru_cache(maxsize=1)
def _restaurant_search_agent() -> Agent[None, str]:
    return make_agent(
        MODEL_PERPLEXITY_SONAR,
        output_type=str,
        name="calories.restaurant.search",
        retries=1,
    )


@lru_cache(maxsize=1)
def _restaurant_extract_agent() -> Agent[None, RestaurantExtract]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=RestaurantExtract,
        name="calories.restaurant.extract",
        retries=2,
    )


async def estimate_restaurant_item(item: str, note_text: str | None = None) -> FoodComponent:
    # Step 1: Perplexity search for official nutrition data
    search_msgs = build_restaurant_search_prompt(item)
    search_result = await run_agent(
        _restaurant_search_agent(),
        step="restaurant.search",
        model_name=MODEL_PERPLEXITY_SONAR,
        user_prompt=search_msgs[0]["content"],
        instructions=(
            "Search for official nutritional information for this restaurant menu item. "
            "Return concise prose with calorie and macro data. Do not return JSON."
        ),
    )

    # Step 2: Gemini extracts structured data with confidence rating
    extract_msgs = build_restaurant_extract_prompt(item, search_result)
    extract = await run_agent(
        _restaurant_extract_agent(),
        step="restaurant.extract",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=extract_msgs[1]["content"],
        instructions=extract_msgs[0]["content"],
    )

    # Step 3: Low confidence → fall back to compound agent
    if extract.confidence == "low":
        from calories.compound_agent import estimate_compound_item
        fallback = await estimate_compound_item(item, note_text=note_text)
        return FoodComponent(
            item=fallback.item,
            calories=fallback.calories,
            protein=fallback.protein,
            fat=fallback.fat,
            carbs=fallback.carbs,
            alcohol_units=fallback.alcohol_units,
            sodium_mg=fallback.sodium_mg,
            potassium_mg=fallback.potassium_mg,
            magnesium_mg=fallback.magnesium_mg,
            reasoning=f"[restaurant search inconclusive, used compound estimate] {fallback.reasoning}",
            source="restaurant",
        )

    return FoodComponent(
        item=item,
        calories=extract.calories,
        protein=extract.protein,
        fat=extract.fat,
        carbs=extract.carbs,
        alcohol_units=extract.alcohol_units,
        sodium_mg=extract.sodium_mg,
        potassium_mg=extract.potassium_mg,
        magnesium_mg=extract.magnesium_mg,
        reasoning=extract.reasoning,
        source="restaurant",
    )
