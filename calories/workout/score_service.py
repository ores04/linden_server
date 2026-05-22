from __future__ import annotations

import asyncio
import importlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from db import supabase_admin
from engine.exercises.models import ExerciseBaseModel
from engine.exercises.registry import fuzzy_match
from engine.scoring.load import buckets_to_scores, calculate_session_load
from engine.scoring.models import BucketLoadResult, BucketScores
from engine.scoring.normalization import (
    normalize_bucket_load,
    normalize_bucket_scores,
    readiness_from_bucket_scores,
)
from calories.workout.load_state_service import (
    apply_workout_load_delta,
    bucket_state_from_scores,
)
from calories.workout.score_models import (
    MatchedExerciseScore,
    MatchedBucketScore,
    SkippedExerciseScore,
    WORKOUT_SCORE_VERSION,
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


@dataclass(frozen=True)
class WorkoutScoreComputation:
    matched_exercises: list[MatchedExerciseScore]
    skipped_exercises: list[SkippedExerciseScore]
    bucket_load_delta: BucketScores
    raw_bucket_load: BucketScores
    cns_modifier: float
    confidence: float
    ambiguity_flags: list[str]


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
        generated_at = datetime.now(timezone.utc)
        computation = calculate_workout_score_delta(
            extraction=extraction,
            user_weight_kg=row.get("user_weight_kg"),
        )
        state_update = await apply_workout_load_delta(
            user_id=str(row["user_id"]),
            workout_score_job_id=job_id,
            bucket_load_delta=computation.bucket_load_delta.model_dump(),
            confidence=computation.confidence,
            cns_modifier=computation.cns_modifier,
            score_version=WORKOUT_SCORE_VERSION,
            generated_at=generated_at,
        )
        result = build_workout_score_result(
            computation=computation,
            bucket_load_state=state_update.after_scores,
            readiness=state_update.readiness_after,
            generated_at=state_update.generated_at,
        )
        await _update_job(
            job_id,
            {
                "status": "complete",
                "result": result.model_dump(mode="json"),
                "error_message": None,
                "completed_at": generated_at.isoformat(),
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
    generated_at = datetime.now(timezone.utc)
    computation = calculate_workout_score_delta(
        extraction=extraction,
        user_weight_kg=user_weight_kg,
    )
    return build_workout_score_result(
        computation=computation,
        bucket_load_state=computation.bucket_load_delta,
        readiness=readiness_from_bucket_scores(computation.bucket_load_delta),
        generated_at=generated_at,
    )


def calculate_workout_score_delta(
    *,
    extraction: TrainingExtractionResult,
    user_weight_kg: float | None,
) -> WorkoutScoreComputation:
    _ensure_exercise_registry_loaded()
    bodyweight = user_weight_kg or _DEFAULT_BODYWEIGHT_KG

    matched: list[MatchedExerciseScore] = []
    skipped: list[SkippedExerciseScore] = []
    all_buckets: list[BucketLoadResult] = []
    cns_modifiers: list[float] = []
    confidences: list[float] = []
    entries = _exercise_entries(extraction)

    for exercise_entry in entries:
        exercise_name = exercise_entry.exercise_name
        exercise = fuzzy_match(exercise_name)
        if exercise is None:
            skipped.append(SkippedExerciseScore(
                exercise_name=exercise_name,
                reason="Exercise was not recognised.",
            ))
            continue

        params = _load_params(exercise_entry, exercise, extraction)
        if params is None:
            skipped.append(SkippedExerciseScore(
                exercise_name=exercise_name,
                reason="Missing sets, reps, duration, or distance.",
            ))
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
        confidences.append(_exercise_confidence(exercise_entry, exercise))
        raw_bucket_scores = buckets_to_scores(load.buckets)
        bucket_load_delta = normalize_bucket_scores(raw_bucket_scores)
        matched.append(
            MatchedExerciseScore(
                exercise_name=exercise_name,
                exercise_id=load.exercise_id,
                sets=sets,
                reps=reps,
                weight_kg=weight_kg,
                rpe=rpe,
                total_raw_load=load.total_raw_load,
                total_adjusted_load=load.total_adjusted_load or load.total_raw_load,
                relative_intensity=load.relative_intensity,
                intensity_modifier=load.intensity_modifier,
                cns_modifier=load.cns_modifier,
                bucket_load_delta=bucket_load_delta.model_dump(),
                buckets=[
                    MatchedBucketScore(
                        **bucket.model_dump(),
                        normalized_load_delta=normalize_bucket_load(bucket.bucket, bucket.muscle_load),
                    )
                    for bucket in load.buckets
                ],
            )
        )

    if not matched:
        raise RuntimeError("No exercises could be matched and scored.")

    raw_bucket_load = buckets_to_scores(all_buckets)
    bucket_load_delta = normalize_bucket_scores(raw_bucket_load)
    cns_modifier = max(cns_modifiers) if cns_modifiers else 1.0
    confidence = _score_confidence(
        confidences,
        matched_count=len(matched),
        total_count=len(entries),
        ambiguity_flags=extraction.ambiguity_flags,
    )
    ambiguity_flags = list(extraction.ambiguity_flags)
    if skipped:
        ambiguity_flags.append("some_exercises_unmatched_or_unscored")
    if len(matched) < len(entries):
        ambiguity_flags.append("score_confidence_reduced_by_skipped_exercises")

    return WorkoutScoreComputation(
        matched_exercises=matched,
        skipped_exercises=skipped,
        bucket_load_delta=bucket_load_delta,
        raw_bucket_load=raw_bucket_load,
        cns_modifier=cns_modifier,
        confidence=confidence,
        ambiguity_flags=ambiguity_flags,
    )


def build_workout_score_result(
    *,
    computation: WorkoutScoreComputation,
    bucket_load_state: BucketScores,
    readiness: float,
    generated_at: datetime,
) -> WorkoutScoreResult:
    return WorkoutScoreResult(
        matched_exercises=computation.matched_exercises,
        skipped_exercises=computation.skipped_exercises,
        bucket_load_delta=computation.bucket_load_delta.model_dump(),
        bucket_load_state=bucket_state_from_scores(bucket_load_state),
        raw_bucket_load=computation.raw_bucket_load.model_dump(),
        cns_modifier=computation.cns_modifier,
        readiness=readiness,
        confidence=computation.confidence,
        ambiguity_flags=computation.ambiguity_flags,
        generated_at=generated_at,
        score_version=WORKOUT_SCORE_VERSION,
    )


def _ensure_exercise_registry_loaded() -> None:
    for module in _EXERCISE_MODULES:
        importlib.import_module(module)


def _row_to_status(row: dict[str, Any]) -> WorkoutScoreJobStatusResponse:
    raw_result = row.get("result")
    result = WorkoutScoreResult.model_validate(raw_result) if raw_result else None
    return WorkoutScoreJobStatusResponse(
        job_id=row["id"],
        status=row["status"],
        error_message=row.get("error_message"),
        result=result,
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
        "duration_seconds": {
            "value": duration_minutes * 60,
            "confidence": extraction.duration_minutes.confidence,
            "source": extraction.duration_minutes.source,
            "inferred_from": extraction.duration_minutes.inferred_from,
        },
        "distance_meters": {"value": None, "confidence": 0.0, "source": "missing", "inferred_from": None},
        "rpe": {
            "value": extraction.perceived_effort.value,
            "confidence": extraction.perceived_effort.confidence,
            "source": extraction.perceived_effort.source,
            "inferred_from": extraction.perceived_effort.inferred_from,
        },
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


def _exercise_confidence(entry: ExtractedExercise, exercise: ExerciseBaseModel) -> float:
    values = [entry.bucket_confidence]
    if exercise.load_type in ("weight", "bodyweight"):
        values.extend([entry.sets.confidence, entry.reps.confidence])
        if exercise.load_type == "weight":
            values.append(entry.weight_kg.confidence)
    elif exercise.load_type == "time":
        values.append(entry.duration_seconds.confidence)
    elif exercise.load_type == "distance":
        values.append(entry.distance_meters.confidence)

    if entry.rpe.source == "missing":
        values.append(0.65)
    elif entry.rpe.source == "inferred":
        values.append(min(entry.rpe.confidence, 0.75))
    else:
        values.append(entry.rpe.confidence)

    present = [value for value in values if value > 0]
    base = sum(present) / len(values) if values else 0.0
    inferred_fields = sum(
        1
        for value in (entry.sets, entry.reps, entry.weight_kg, entry.duration_seconds, entry.distance_meters, entry.rpe)
        if value.source == "inferred"
    )
    penalty = 0.95 ** inferred_fields
    return max(0.0, min(1.0, base * penalty))


def _score_confidence(
    field_confidences: list[float],
    *,
    matched_count: int,
    total_count: int,
    ambiguity_flags: list[str],
) -> float:
    if not field_confidences or total_count <= 0:
        return 0.0
    base_confidence = sum(field_confidences) / len(field_confidences)
    matched_ratio = matched_count / total_count
    confidence = base_confidence * (0.5 + 0.5 * matched_ratio)
    if ambiguity_flags:
        confidence *= 0.9
    return round(max(0.0, min(1.0, confidence)), 3)


def _number(value: object) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    return None
