from __future__ import annotations

import asyncio

from fastapi import HTTPException
from starlette.background import BackgroundTasks

from calories.food.models import FoodPipelineInputModel, FoodPipelineOutputModel
from calories.food.pipeline import run_food_pipeline
from calories.infer_agent import infer_food_note
from calories.intake.models import IntakePipelineInputModel
from calories.intake.pipeline import run_intake_pipeline
from calories.process_note.models import (
    ProcessNotePipelineErrorModel,
    ProcessNotePipelineInputModel,
    ProcessNotePipelineOutputModel,
)
from calories.water.models import WaterPipelineInputModel
from calories.water.pipeline import run_water_pipeline
from calories.workout.pipeline import run_workout_pipeline
from calories.workout.pipeline_models import WorkoutPipelineInputModel
from log_events import ErrorEvent, emit


async def _noop() -> None:
    return None


def _is_complete_inference(infer: object) -> bool:
    return (
        getattr(infer, "can_infer", False)
        and getattr(infer, "calories", None) is not None
        and getattr(infer, "protein", None) is not None
        and getattr(infer, "fat", None) is not None
        and getattr(infer, "carbs", None) is not None
    )


async def run_process_note_pipeline(
    req: ProcessNotePipelineInputModel,
    user_id: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> ProcessNotePipelineOutputModel:
    intake = await run_intake_pipeline(
        IntakePipelineInputModel(text=req.text, previous_text=req.previous_text)
    )

    if intake.edit_delta is not None:
        infer = await infer_food_note(req.previous_text or "", req.text)
        if _is_complete_inference(infer):
            food = FoodPipelineOutputModel(
                calories=infer.calories,
                protein=infer.protein,
                fat=infer.fat,
                carbs=infer.carbs,
                reasoning=infer.reasoning,
                source="inferred",
            )
            return ProcessNotePipelineOutputModel(intake=intake, food=food)

    has_food = bool(
        intake.singular_items or intake.compound_items or intake.restaurant_items or intake.brand_items
    )
    raw = await asyncio.gather(
        run_food_pipeline(
            FoodPipelineInputModel(
                singular_items=intake.singular_items,
                compound_items=intake.compound_items,
                restaurant_items=intake.restaurant_items,
                brand_items=intake.brand_items,
                note_text=req.text,
            )
        )
        if has_food
        else _noop(),
        run_water_pipeline(WaterPipelineInputModel(water_items=intake.water))
        if intake.water
        else _noop(),
        run_workout_pipeline(
            WorkoutPipelineInputModel(
                workout_text=intake.workout,
                user_weight_kg=req.user_weight_kg,
                user_age=req.user_age,
                user_sex=req.user_sex,
                user_height_cm=req.user_height_cm,
                lthr=req.lthr,
            ),
            user_id=user_id,
            background_tasks=background_tasks,
        )
        if intake.workout
        else _noop(),
        return_exceptions=True,
    )

    errors: list[ProcessNotePipelineErrorModel] = []
    first_exc: Exception | None = None
    for pipeline, result in zip(("food", "water", "workout"), raw):
        if isinstance(result, Exception):
            emit(ErrorEvent(state="fan_out", detail=str(result)))
            errors.append(
                ProcessNotePipelineErrorModel(
                    pipeline=pipeline,  # type: ignore[arg-type]
                    detail=str(result),
                )
            )
            if first_exc is None:
                first_exc = result

    if first_exc is not None:
        if isinstance(first_exc, HTTPException):
            raise first_exc
        raise HTTPException(status_code=502, detail=str(first_exc)) from first_exc

    food_result, water_result, workout_result = raw
    if food_result is None and water_result is None and workout_result is None:
        raise HTTPException(
            status_code=422,
            detail="Note could not be parsed into any recognised category",
        )

    return ProcessNotePipelineOutputModel(
        intake=intake,
        food=food_result,
        water=water_result,
        workout=workout_result,
        errors=errors,
    )
