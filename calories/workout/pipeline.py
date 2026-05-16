from __future__ import annotations

import asyncio

from fastapi import HTTPException
from starlette.background import BackgroundTasks

from calories.models import WorkoutNutriResponse
from calories.workout.agent import run_workout_agent
from calories.workout.calorie_calculator import (
    DeterministicWorkoutCaloriesUnavailable,
    calculate_workout_calories_from_training,
    checkin_only_workout_response,
)
from calories.workout.checkin_extraction_agent import extract_checkin_data
from calories.workout.pipeline_models import (
    WorkoutPipelineInputModel,
    WorkoutPipelineOutputModel,
)
from calories.workout.score_service import create_workout_score_job, process_workout_score_job
from calories.workout.session_classifier import classify_session
from calories.workout.training_extraction_agent import (
    TrainingExtractionRequest,
    TrainingExtractionResult,
    extract_training_data,
)
from log_events import ErrorEvent, emit


_TRAINING_SESSION_TYPES = frozenset({
    "gym", "run", "bike", "swim", "hike", "row",
    "hyrox_race_simulation", "yoga", "sports", "mixed",
})


async def run_workout_pipeline(
    req: WorkoutPipelineInputModel,
    user_id: str | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> WorkoutPipelineOutputModel:
    try:
        classification = await classify_session(req.workout_text)
        session_type = classification.session_type
        is_training = session_type in _TRAINING_SESSION_TYPES
        is_checkin = session_type in ("checkin", "mixed")

        training_extraction: TrainingExtractionResult | None = None
        checkin_extraction = None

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
                    training_extraction = res  # type: ignore[assignment]
                else:
                    checkin_extraction = res

        calorie_result = await _calculate_calories(
            req=req,
            session_type=session_type,
            training_extraction=training_extraction,
        )
        score_job_id = await _queue_score_job(
            req=req,
            user_id=user_id,
            background_tasks=background_tasks,
            session_type=session_type,
            training_extraction=training_extraction,
        )

        return _to_pipeline_output(
            calorie_result,
            session_type=session_type,
            score_job_id=score_job_id,
            training_extraction=training_extraction,
            checkin_extraction=checkin_extraction,
        )
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc


async def _calculate_calories(
    *,
    req: WorkoutPipelineInputModel,
    session_type: str,
    training_extraction: TrainingExtractionResult | None,
) -> WorkoutNutriResponse:
    if training_extraction is None:
        if session_type in ("checkin", "rest"):
            return checkin_only_workout_response()
        return await _fallback_calories(req)

    try:
        return await calculate_workout_calories_from_training(
            extraction=training_extraction,
            session_type=session_type,
            weight_kg=req.user_weight_kg,
            age=req.user_age,
            sex=req.user_sex,
            lthr=req.lthr,
        )
    except DeterministicWorkoutCaloriesUnavailable as exc:
        emit(ErrorEvent(state="workout_deterministic_calories", detail=str(exc)))
        return await _fallback_calories(req)


async def _fallback_calories(req: WorkoutPipelineInputModel) -> WorkoutNutriResponse:
    return await run_workout_agent(
        text=req.workout_text,
        weight_kg=req.user_weight_kg,
        age=req.user_age,
        sex=req.user_sex,
        height_cm=req.user_height_cm,
        lthr=req.lthr,
    )


async def _queue_score_job(
    *,
    req: WorkoutPipelineInputModel,
    user_id: str | None,
    background_tasks: BackgroundTasks | None,
    session_type: str,
    training_extraction: TrainingExtractionResult | None,
):
    if user_id is None or training_extraction is None or session_type not in _TRAINING_SESSION_TYPES:
        return None

    response = await create_workout_score_job(
        user_id=user_id,
        input_note=req.workout_text,
        session_type=session_type,
        training_extraction=training_extraction,
        user_weight_kg=req.user_weight_kg,
    )
    if background_tasks is not None:
        background_tasks.add_task(process_workout_score_job, str(response.job_id))
    else:
        asyncio.create_task(process_workout_score_job(str(response.job_id)))
    return response.job_id


def _to_pipeline_output(
    calorie_result: WorkoutNutriResponse,
    *,
    session_type: str,
    score_job_id,
    training_extraction: TrainingExtractionResult | None,
    checkin_extraction,
) -> WorkoutPipelineOutputModel:
    return WorkoutPipelineOutputModel(
        kcal_min=calorie_result.kcal_min,
        kcal_max=calorie_result.kcal_max,
        method_used=calorie_result.method_used,
        confidence=calorie_result.confidence,
        protein_g=calorie_result.protein_g,
        recovery_carbs_g=calorie_result.carbs_g,
        recovery_reasoning=calorie_result.recovery_reasoning,
        clarification_needed=calorie_result.clarification_needed,
        clarification_question=calorie_result.clarification_question,
        tools_used=calorie_result.tools_used,
        z1_z2_minutes=calorie_result.z1_z2_minutes,
        z3_minutes=calorie_result.z3_minutes,
        z4_z5_minutes=calorie_result.z4_z5_minutes,
        session_type=session_type,  # type: ignore[arg-type]
        score_job_id=score_job_id,
        training_extraction=training_extraction,
        checkin_extraction=checkin_extraction,
    )
