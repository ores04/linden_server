from __future__ import annotations

import asyncio
import importlib
import uuid
from datetime import datetime, timezone
from typing import Any

from db import supabase_admin
from engine.exercises.models import ExerciseBaseModel
from engine.exercises.registry import fuzzy_match
from engine.scoring.load import buckets_to_scores, calculate_session_load
from engine.scoring.models import BucketLoadResult, ScoringResult
from calories.workout.score_models import (
    MatchedExerciseScore,
    SkippedExerciseScore,
    WorkoutScoreJobCreateResponse,
    WorkoutScoreJobStatusResponse,
    WorkoutScoreResult,
)
from calories.workout.training_extraction_agent import ExtractedExercise, TrainingExtractionResult
from log_events import ErrorEvent, WorkoutScoreJobEvent, emit

_DEFAULT_BODYWEIGHT_KG = 70.0
_EXERCISE_MODULES = (
    "engine.exercises.strength",
    "engine.exercises.cardio",
    "engine.exercises.hyrox",
)


async def create_workout_score_job(
    *,
    user_id: str,
    input_note: str,
    session_type: str,
    training_extraction: TrainingExtractionResult,
    user_weight_kg: float | None,
) -> WorkoutScoreJobCreateResponse:
    job_id = uuid.uuid4()
    row = {
        "id": str(job_id),
        "user_id": user_id,
        "status": "pending",
        "input_note": input_note,
        "session_type": session_type,
        "training_extraction": training_extraction.model_dump(),
        "user_weight_kg": user_weight_kg,
        "result": None,
        "error_message": None,
    }

    def _insert() -> None:
        supabase_admin.schema("linden_public").table("workout_score_jobs").insert(row).execute()

    await asyncio.to_thread(_insert)
    emit(
        WorkoutScoreJobEvent(
            stage="create",
            outcome="pending",
            job_id=str(job_id),
            user_id=user_id,
        )
    )
    return WorkoutScoreJobCreateResponse(job_id=job_id)


async def get_workout_score_job_for_user(
    *,
    job_id: str,
    user_id: str,
) -> WorkoutScoreJobStatusResponse | None:
    row = await _fetch_job(job_id)
    if row is None or str(row.get("user_id")) != user_id:
        return None
    return _row_to_status(row)


async def process_workout_score_job(job_id: str) -> None:
    try:
        emit(WorkoutScoreJobEvent(stage="process", outcome="started", job_id=job_id))
        await _update_job(job_id, {"status": "processing", "error_message": None})
        row = await _fetch_job(job_id)
        if row is None:
            raise RuntimeError(f"Workout score job not found: {job_id}")
        extraction = TrainingExtractionResult.model_validate(row["training_extraction"])
        result = calculate_workout_score(
            extraction=extraction,
            user_weight_kg=row.get("user_weight_kg"),
        )
        await _update_job(
            job_id,
            {
                "status": "complete",
                "result": result.model_dump(),
                "error_message": None,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        emit(WorkoutScoreJobEvent(stage="process", outcome="complete", job_id=job_id))
    except Exception as exc:
        emit(ErrorEvent(state="workout_score_job", detail=str(exc)))
        await _update_job(
            job_id,
            {
                "status": "failed",
                "result": None,
                "error_message": str(exc),
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        emit(
            WorkoutScoreJobEvent(
                stage="process",
                outcome="failed",
                job_id=job_id,
                detail=str(exc),
            )
        )


def calculate_workout_score(
    *,
    extraction: TrainingExtractionResult,
    user_weight_kg: float | None,
) -> WorkoutScoreResult:
    _ensure_exercise_registry_loaded()
    bodyweight = user_weight_kg or _DEFAULT_BODYWEIGHT_KG

    matched: list[MatchedExerciseScore] = []
    skipped: list[SkippedExerciseScore] = []
    all_buckets: list[BucketLoadResult] = []
    cns_modifiers: list[float] = []
    confidences: list[float] = []

    for exercise_entry in _exercise_entries(extraction):
        exercise_name = exercise_entry.exercise_name
        exercise = fuzzy_match(exercise_name)
        if exercise is None:
            skipped.append(SkippedExerciseScore(exercise_name=exercise_name, reason="No registry match."))
            continue

        params = _load_params(exercise_entry, exercise, extraction)
        if params is None:
            skipped.append(SkippedExerciseScore(exercise_name=exercise_name, reason="Missing load inputs."))
            continue

        sets, reps, weight_kg, rpe = params
        load = calculate_session_load(
            exercise=exercise,
            sets=int(sets),
            reps=int(reps),
            weight_kg=weight_kg,
            bodyweight_kg=bodyweight,
            rpe=rpe,
        )
        all_buckets.extend(load.buckets)
        cns_modifiers.append(load.cns_modifier)
        confidences.append(_exercise_confidence(exercise_entry))
        matched.append(
            MatchedExerciseScore(
                exercise_name=exercise_name,
                exercise_id=load.exercise_id,
                sets=sets,
                reps=reps,
                weight_kg=weight_kg,
                rpe=rpe,
                total_raw_load=load.total_raw_load,
                cns_modifier=load.cns_modifier,
                buckets=[bucket.model_dump() for bucket in load.buckets],
            )
        )

    if not matched:
        raise RuntimeError("No exercises could be matched and scored.")

    bucket_scores = buckets_to_scores(all_buckets)
    cns_modifier = max(cns_modifiers) if cns_modifiers else 1.0
    confidence = round(sum(confidences) / len(confidences), 3) if confidences else 0.0
    scoring = ScoringResult(
        bucket_scores=bucket_scores,
        cns_modifier=cns_modifier,
        confidence=confidence,
        calculated_at=datetime.now(timezone.utc),
    )
    return WorkoutScoreResult(
        matched_exercises=matched,
        skipped_exercises=skipped,
        bucket_scores=bucket_scores.model_dump(),
        bucket_freshness=bucket_scores.freshness(),
        cns_modifier=cns_modifier,
        readiness=scoring.readiness,
        confidence=confidence,
        ambiguity_flags=extraction.ambiguity_flags,
    )


def _ensure_exercise_registry_loaded() -> None:
    for module in _EXERCISE_MODULES:
        importlib.import_module(module)


def _row_to_status(row: dict[str, Any]) -> WorkoutScoreJobStatusResponse:
    return WorkoutScoreJobStatusResponse(
        job_id=row["id"],
        status=row["status"],
        error_message=row.get("error_message"),
        result=row.get("result"),
    )


async def _fetch_job(job_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            supabase_admin.schema("linden_public")
            .table("workout_score_jobs")
            .select("id,user_id,status,error_message,result,training_extraction,user_weight_kg")
            .eq("id", job_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _update_job(job_id: str, updates: dict[str, Any]) -> None:
    def _query() -> None:
        supabase_admin.schema("linden_public").table("workout_score_jobs").update(updates).eq("id", job_id).execute()

    await asyncio.to_thread(_query)


def _exercise_entries(extraction: TrainingExtractionResult) -> list[ExtractedExercise]:
    if extraction.exercises:
        return extraction.exercises

    duration_minutes = _number(extraction.duration_minutes.value)
    if duration_minutes is None:
        return []

    synthetic = {
        "exercise_name": "easy run",
        "sets": {"value": 1, "confidence": 0.5, "source": "inferred", "inferred_from": "session duration"},
        "reps": {"value": 1, "confidence": 0.5, "source": "inferred", "inferred_from": "session duration"},
        "weight_kg": {"value": 0, "confidence": 0.5, "source": "inferred", "inferred_from": "bodyweight activity"},
        "duration_seconds": {"value": duration_minutes * 60, "confidence": extraction.duration_minutes.confidence, "source": extraction.duration_minutes.source, "inferred_from": extraction.duration_minutes.inferred_from},
        "distance_meters": {"value": None, "confidence": 0.0, "source": "missing", "inferred_from": None},
        "rpe": {"value": extraction.perceived_effort.value, "confidence": extraction.perceived_effort.confidence, "source": extraction.perceived_effort.source, "inferred_from": extraction.perceived_effort.inferred_from},
        "soreness_mentioned": False,
        "fatigue_language": None,
        "primary_bucket": "quad_knee",
        "secondary_bucket": "posterior",
        "eccentric_coefficient": 1.0,
        "bucket_confidence": 0.5,
    }
    return [ExtractedExercise.model_validate(synthetic)]


def _load_params(
    entry: ExtractedExercise,
    exercise: ExerciseBaseModel,
    extraction: TrainingExtractionResult,
) -> tuple[float, float, float, float | None] | None:
    sets = _number(entry.sets.value) or 1.0
    weight_kg = _number(entry.weight_kg.value) or 0.0
    rpe = _number(entry.rpe.value) or _number(extraction.perceived_effort.value)

    if exercise.load_type == "time":
        seconds = _number(entry.duration_seconds.value)
        if seconds is None:
            duration_minutes = _number(extraction.duration_minutes.value)
            seconds = duration_minutes * 60 if duration_minutes is not None else None
        if seconds is None:
            return None
        return 1.0, max(seconds, 1.0), weight_kg, rpe

    if exercise.load_type == "distance":
        meters = _number(entry.distance_meters.value)
        if meters is None:
            distance_km = _number(extraction.distance_km.value)
            meters = distance_km * 1000 if distance_km is not None else None
        if meters is None:
            return None
        return 1.0, max(meters, 1.0), weight_kg, rpe

    reps = _number(entry.reps.value)
    if reps is None:
        return None
    return max(sets, 1.0), max(reps, 1.0), weight_kg, rpe


def _exercise_confidence(entry: ExtractedExercise) -> float:
    values = [
        entry.sets.confidence,
        entry.reps.confidence,
        entry.weight_kg.confidence,
        entry.duration_seconds.confidence,
        entry.distance_meters.confidence,
        entry.bucket_confidence,
    ]
    present = [value for value in values if value > 0]
    return sum(present) / len(present) if present else 0.0


def _number(value: object) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    return None
