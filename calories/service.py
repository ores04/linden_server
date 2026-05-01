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
from calories.workout.checkin_extraction_agent import extract_checkin_data
from calories.workout.session_classifier import classify_session
from calories.workout.training_extraction_agent import (
    TrainingExtractionRequest,
    extract_training_data,
)
from calories.models import (
    ComposedNutriResponse,
    FoodComponent,
    FoodNutriResponse,
    ProcessNoteRequest,
    WaterNutriResponse,
    WorkoutNutriResponse,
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

    raw = await asyncio.gather(
        _handle_food_items(parsed.singular_items, parsed.compound_items, parsed.restaurant_items)
        if has_food else _noop(),
        _handle_water(parsed.water) if parsed.water else _noop(),
        _handle_workout(parsed.workout, req) if parsed.workout else _noop(),
        return_exceptions=True,
    )

    # Log every failure before raising the first one (#6)
    first_exc: Exception | None = None
    for r in raw:
        if isinstance(r, Exception):
            emit(ErrorEvent(state="fan_out", detail=str(r)))
            if first_exc is None:
                first_exc = r
    if first_exc is not None:
        if isinstance(first_exc, HTTPException):
            raise first_exc
        raise HTTPException(status_code=502, detail=str(first_exc)) from first_exc

    food_result, water_result, workout_result = raw

    # Guard against fully-empty response (#2)
    if food_result is None and water_result is None and workout_result is None:
        raise HTTPException(status_code=422, detail="Note could not be parsed into any recognised category")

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
    # Per-item error isolation: failed items are logged and skipped (#1)
    raw = await asyncio.gather(*tasks, return_exceptions=True)

    components: list[FoodComponent] = []
    for item_result in raw:
        if isinstance(item_result, Exception):
            emit(ErrorEvent(state="food_item", detail=str(item_result)))
        else:
            components.append(item_result)

    if not components:
        raise HTTPException(status_code=502, detail="All food item agents failed")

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


_TRAINING_SESSION_TYPES = frozenset({
    "gym", "run", "bike", "swim", "hike", "row",
    "hyrox_race_simulation", "yoga", "sports", "mixed",
})

async def _handle_workout(workout_text: str, req: ProcessNoteRequest) -> WorkoutNutriResponse:  # #5
    try:
        calorie_result, classification = await asyncio.gather(
            run_workout_agent(
                text=workout_text,
                weight_kg=req.user_weight_kg,
                age=req.user_age,
                sex=req.user_sex,
                height_cm=req.user_height_cm,
            ),
            classify_session(workout_text),
        )
        calorie_result.session_type = classification.session_type

        session_type = classification.session_type
        is_training = session_type in _TRAINING_SESSION_TYPES
        is_checkin = session_type in ("checkin", "mixed")

        extraction_tasks: dict[str, object] = {}
        if is_training:
            extraction_tasks["training"] = extract_training_data(
                TrainingExtractionRequest(
                    note_content=workout_text,
                    session_type=session_type,
                    user_weight_kg=req.user_weight_kg,
                )
            )
        if is_checkin:
            extraction_tasks["checkin"] = extract_checkin_data(workout_text)

        if extraction_tasks:
            extraction_results = await asyncio.gather(
                *extraction_tasks.values(), return_exceptions=True
            )
            for key, res in zip(extraction_tasks.keys(), extraction_results):
                if isinstance(res, Exception):
                    emit(ErrorEvent(state=f"{key}_extraction", detail=str(res)))
                elif key == "training":
                    calorie_result.training_extraction = res  # type: ignore[assignment]
                else:
                    calorie_result.checkin_extraction = res  # type: ignore[assignment]

        return calorie_result
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
