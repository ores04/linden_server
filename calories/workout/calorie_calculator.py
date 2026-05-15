from __future__ import annotations

from typing import Literal

from calories.models import WorkoutNutriResponse
from calories.workout.agent import (
    _DEFAULT_AGE,
    _DEFAULT_WEIGHT_KG,
    _compute_recovery,
    _derive_zone_minutes,
)
from calories.workout.constants import get_closest_met_value
from calories.workout.models import CalorieEstimate
from calories.workout.training_extraction_agent import ExtractedExercise, TrainingExtractionResult

_SESSION_MET_VALUES: dict[str, tuple[float, Literal["cardio", "resistance"]]] = {
    "bike": (7.0, "cardio"),
    "swim": (6.0, "cardio"),
    "hike": (5.3, "cardio"),
    "row": (7.0, "cardio"),
    "gym": (5.0, "resistance"),
    "hyrox_race_simulation": (8.0, "cardio"),
    "yoga": (2.5, "resistance"),
    "sports": (7.0, "cardio"),
    "mixed": (6.0, "cardio"),
}


class DeterministicWorkoutCaloriesUnavailable(RuntimeError):
    pass


def _value_number(value: object) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    return None


def _extracted_number(field: object) -> float | None:
    return _value_number(getattr(field, "value", None))


def _first_volume_exercise(exercises: list[ExtractedExercise]) -> ExtractedExercise | None:
    for exercise in exercises:
        if (
            _extracted_number(exercise.sets) is not None
            and _extracted_number(exercise.reps) is not None
            and _extracted_number(exercise.weight_kg) is not None
        ):
            return exercise
    return None


def _round_range(raw_kcal: float, method_used: Literal["hr", "volume", "met"], confidence: Literal["high", "medium", "low"]) -> CalorieEstimate:
    return CalorieEstimate(
        kcal_min=round(raw_kcal * 0.85 / 5) * 5,
        kcal_max=round(raw_kcal * 1.15 / 5) * 5,
        method_used=method_used,
        confidence=confidence,
    )


async def calculate_workout_calories_from_training(
    *,
    extraction: TrainingExtractionResult,
    session_type: str,
    weight_kg: float | None,
    age: int | None,
    sex: Literal["male", "female"] | None,
    lthr: float | None,
) -> WorkoutNutriResponse:
    weight = weight_kg or _DEFAULT_WEIGHT_KG
    duration_minutes = _extracted_number(extraction.duration_minutes)
    avg_hr = _extracted_number(extraction.avg_hr)

    if avg_hr is not None and duration_minutes is not None:
        return _calculate_hr_result(
            avg_hr=avg_hr,
            duration_minutes=duration_minutes,
            weight=weight,
            age=age or _DEFAULT_AGE,
            sex=sex,
            lthr=lthr,
        )

    volume_exercise = _first_volume_exercise(extraction.exercises)
    if volume_exercise is not None:
        return _calculate_volume_result(
            exercises=extraction.exercises,
            weight=weight,
        )

    if duration_minutes is not None:
        return await _calculate_met_result(
            session_type=session_type,
            duration_minutes=duration_minutes,
            weight=weight,
        )

    raise DeterministicWorkoutCaloriesUnavailable("Training extraction does not include HR, volume, or duration.")


def checkin_only_workout_response() -> WorkoutNutriResponse:
    return WorkoutNutriResponse(
        kcal_min=0,
        kcal_max=0,
        method_used="llm",
        confidence="low",
        protein_g=0,
        carbs_g=0,
        recovery_reasoning="Check-in only; no active training calories estimated.",
        clarification_needed=False,
        clarification_question=None,
        tools_used=[],
    )


def _calculate_hr_result(
    *,
    avg_hr: float,
    duration_minutes: float,
    weight: float,
    age: int,
    sex: Literal["male", "female"] | None,
    lthr: float | None,
) -> WorkoutNutriResponse:
    male_rate = (-55.0969 + 0.6309 * avg_hr + 0.1988 * weight + 0.2017 * age) / 4.184
    female_rate = (-20.4022 + 0.4472 * avg_hr - 0.1263 * weight + 0.074 * age) / 4.184
    if sex == "male":
        rate = male_rate
    elif sex == "female":
        rate = female_rate
    else:
        rate = (male_rate + female_rate) / 2.0
    raw_kcal = max(rate, 3.0) * duration_minutes
    estimate = _round_range(raw_kcal, "hr", "high")
    recovery = _compute_recovery("cardio", (estimate.kcal_min + estimate.kcal_max) // 2, weight)

    effective_lthr = lthr
    if effective_lthr is None:
        effective_lthr = 0.80 * (220 - age)
    z1_z2, z3, z4_z5 = _derive_zone_minutes(avg_hr, duration_minutes, effective_lthr)

    return WorkoutNutriResponse(
        kcal_min=estimate.kcal_min,
        kcal_max=estimate.kcal_max,
        method_used=estimate.method_used,
        confidence=estimate.confidence,
        protein_g=recovery.protein_g,
        carbs_g=recovery.recovery_carbs_g,
        recovery_reasoning=recovery.reasoning,
        tools_used=["deterministic_hr_calories"],
        z1_z2_minutes=z1_z2,
        z3_minutes=z3,
        z4_z5_minutes=z4_z5,
    )


def _calculate_volume_result(
    *,
    exercises: list[ExtractedExercise],
    weight: float,
) -> WorkoutNutriResponse:
    raw_kcal = 0.0
    used = 0
    for exercise in exercises:
        sets = _extracted_number(exercise.sets)
        reps = _extracted_number(exercise.reps)
        load_kg = _extracted_number(exercise.weight_kg)
        if sets is None or reps is None or load_kg is None:
            continue
        raw_kcal += sets * reps * load_kg * 0.00011 * (weight / 70.0) * 1.12
        raw_kcal += (90 * sets / 3600.0) * 1.2 * weight / 60.0
        used += 1

    if used == 0:
        raise DeterministicWorkoutCaloriesUnavailable("No volume-load exercise was calculable.")

    estimate = _round_range(raw_kcal, "volume", "medium")
    recovery = _compute_recovery("resistance", (estimate.kcal_min + estimate.kcal_max) // 2, weight)
    return WorkoutNutriResponse(
        kcal_min=estimate.kcal_min,
        kcal_max=estimate.kcal_max,
        method_used=estimate.method_used,
        confidence=estimate.confidence,
        protein_g=recovery.protein_g,
        carbs_g=recovery.recovery_carbs_g,
        recovery_reasoning=recovery.reasoning,
        tools_used=["deterministic_volume_calories"],
    )


async def _calculate_met_result(
    *,
    session_type: str,
    duration_minutes: float,
    weight: float,
) -> WorkoutNutriResponse:
    if session_type == "run":
        _, met = await get_closest_met_value("Running", "running workout")
        modality: Literal["cardio", "resistance"] = "cardio"
        raw_kcal = met * weight * (duration_minutes / 60.0) * 1.06
    else:
        met, modality = _SESSION_MET_VALUES.get(session_type, (5.0, "cardio"))
        raw_kcal = met * weight * (duration_minutes / 60.0)

    estimate = _round_range(raw_kcal, "met", "low")
    recovery = _compute_recovery(modality, (estimate.kcal_min + estimate.kcal_max) // 2, weight)
    return WorkoutNutriResponse(
        kcal_min=estimate.kcal_min,
        kcal_max=estimate.kcal_max,
        method_used=estimate.method_used,
        confidence=estimate.confidence,
        protein_g=recovery.protein_g,
        carbs_g=recovery.recovery_carbs_g,
        recovery_reasoning=recovery.reasoning,
        tools_used=["deterministic_met_calories"],
    )
