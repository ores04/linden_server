from __future__ import annotations

import asyncio

from fastapi import HTTPException

from calories.compound_agent import estimate_compound_item
from calories.infer_agent import infer_food_note
from calories.intake_agent import parse_note
from calories.restaurant_agent import estimate_restaurant_item
from calories.singular_agent import estimate_singular_item
from calories.water_agent import estimate_water_note
from calories.workout.agent import run_workout_agent
from calories.models import (
    ComposedNutriResponse,
    FoodComponent,
    FoodNutriResponse,
    ProcessNoteRequest,
    WaterNutriResponse,
)
from log_events import ErrorEvent, emit


async def process_note(req: ProcessNoteRequest) -> ComposedNutriResponse:
    parsed = await parse_note(req.text, req.previous_text)

    # ── Edit-delta fast path ───────────────────────────────────────────────────
    if parsed.edit_delta is not None:
        infer = await infer_food_note(req.previous_text or "", req.text)
        if (
            infer.can_infer
            and infer.calories is not None
            and infer.protein is not None
            and infer.fat is not None
            and infer.carbs is not None
        ):
            food = FoodNutriResponse(
                calories=infer.calories,
                protein=infer.protein,
                fat=infer.fat,
                carbs=infer.carbs,
                reasoning=infer.reasoning,
                source="inferred",
            )
            return ComposedNutriResponse(food=food)
        # can_infer=False: fall through to fan-out using items already in parsed

    # ── Parallel fan-out ───────────────────────────────────────────────────────
    has_food = bool(parsed.singular_items or parsed.compound_items or parsed.restaurant_items)

    food_result, water_result, workout_result = await asyncio.gather(
        _handle_food_items(parsed.singular_items, parsed.compound_items, parsed.restaurant_items)
        if has_food else _noop(),
        _handle_water(parsed.water) if parsed.water else _noop(),
        _handle_workout(parsed.workout, req) if parsed.workout else _noop(),
        return_exceptions=True,
    )

    for result in (food_result, water_result, workout_result):
        if isinstance(result, Exception):
            if isinstance(result, HTTPException):
                raise result
            raise HTTPException(status_code=502, detail=str(result)) from result

    return ComposedNutriResponse(
        food=food_result,
        water=water_result,
        workout=workout_result,
    )


# ── Private helpers ─────────────────────────────────────────────────────────────

async def _noop() -> None:
    return None


async def _handle_food_items(
    singular: list[str],
    compound: list[str],
    restaurant: list[str],
) -> FoodNutriResponse:
    tasks = [
        *[estimate_singular_item(item) for item in singular],
        *[estimate_compound_item(item) for item in compound],
        *[estimate_restaurant_item(item) for item in restaurant],
    ]
    components: list[FoodComponent] = list(await asyncio.gather(*tasks))

    total_calories = sum(c.calories for c in components)
    total_protein = round(sum(c.protein for c in components), 1)
    total_fat = round(sum(c.fat for c in components), 1)
    total_carbs = round(sum(c.carbs for c in components), 1)

    sources = {c.source for c in components}
    source = next(iter(sources)) if len(sources) == 1 else "mixed"

    reasoning = "; ".join(f"{c.item}: {c.calories} kcal" for c in components)

    return FoodNutriResponse(
        calories=total_calories,
        protein=total_protein,
        fat=total_fat,
        carbs=total_carbs,
        reasoning=reasoning,
        source=source,
        components=components if len(components) > 1 else None,
    )


async def _handle_water(water_items: list[str]) -> WaterNutriResponse:
    text = ", ".join(water_items)
    water = await estimate_water_note(text)
    return WaterNutriResponse(
        amount_ml=water.amount_ml,
        reasoning=water.reasoning,
        source=water.source,
    )


async def _handle_workout(workout_text: str, req: ProcessNoteRequest) -> object:
    try:
        return await run_workout_agent(
            text=workout_text,
            weight_kg=req.user_weight_kg,
            age=req.user_age,
            sex=req.user_sex,
            height_cm=req.user_height_cm,
        )
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
