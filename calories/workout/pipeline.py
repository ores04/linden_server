from __future__ import annotations

import asyncio

from fastapi import HTTPException

from calories.workout.agent import run_workout_agent
from calories.workout.checkin_extraction_agent import extract_checkin_data
from calories.workout.pipeline_models import (
    WorkoutPipelineInputModel,
    WorkoutPipelineOutputModel,
)
from calories.workout.session_classifier import classify_session
from calories.workout.training_extraction_agent import (
    TrainingExtractionRequest,
    extract_training_data,
)
from log_events import ErrorEvent, emit


_TRAINING_SESSION_TYPES = frozenset({
    "gym", "run", "bike", "swim", "hike", "row",
    "hyrox_race_simulation", "yoga", "sports", "mixed",
})


async def run_workout_pipeline(req: WorkoutPipelineInputModel) -> WorkoutPipelineOutputModel:
    try:
        calorie_result, classification = await asyncio.gather(
            run_workout_agent(
                text=req.workout_text,
                weight_kg=req.user_weight_kg,
                age=req.user_age,
                sex=req.user_sex,
                height_cm=req.user_height_cm,
                lthr=req.lthr,
            ),
            classify_session(req.workout_text),
        )
        calorie_result.session_type = classification.session_type

        session_type = classification.session_type
        is_training = session_type in _TRAINING_SESSION_TYPES
        is_checkin = session_type in ("checkin", "mixed")

        extraction_tasks: dict[str, object] = {}
        if is_training:
            extraction_tasks["training"] = extract_training_data(
                TrainingExtractionRequest(
                    note_content=req.workout_text,
                    session_type=session_type,
                    user_weight_kg=req.user_weight_kg,
                )
            )
        if is_checkin:
            extraction_tasks["checkin"] = extract_checkin_data(req.workout_text)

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

        return WorkoutPipelineOutputModel.model_validate(calorie_result.model_dump())
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
