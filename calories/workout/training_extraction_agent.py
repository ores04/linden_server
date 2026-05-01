from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from calories._agent_base import make_agent, run_agent
from calories.workout.models import BucketTotal, SessionType
from calories.workout.workout_consts import (
    BUCKET_LOOKUP,
    CNS_COMPOUND_EXERCISE_THRESHOLD,
    CNS_COMPOUND_INCREMENT,
    CNS_HIGH_RPE_INCREMENT,
    CNS_HIGH_RPE_MAX_COUNT,
    CNS_HIGH_RPE_THRESHOLD,
    CNS_MODIFIER_BASE,
    CNS_MODIFIER_CAP,
    CNS_SESSION_PE_INCREMENT,
    CNS_SESSION_PE_THRESHOLD,
    DISTANCE_LOAD_DIVISOR,
    TENDON_LOAD_FRACTION,
    TIME_LOAD_PER_MINUTE,
)

MODEL_GEMINI_FLASH = "openrouter:google/gemini-3-flash-preview"

PRIMARY_BUCKET_WEIGHT = 0.75
SECONDARY_BUCKET_WEIGHT = 0.25

AMBIGUITY_PENALTY_PER_FLAG = 0.05
MAX_AMBIGUITY_PENALTY = 0.20


class TrainingExtractionRequest(BaseModel):
    note_content: str
    session_type: SessionType
    user_weight_kg: float | None = None
    extraction_version: str = "1.0.0"


class ExtractedValue(BaseModel):
    value: float | int | str | None
    confidence: float
    source: Literal["explicit", "inferred", "missing"]
    inferred_from: str | None = None


class ExtractedExercise(BaseModel):
    exercise_name: str
    sets: ExtractedValue
    reps: ExtractedValue
    weight_kg: ExtractedValue
    duration_seconds: ExtractedValue
    distance_meters: ExtractedValue
    rpe: ExtractedValue
    soreness_mentioned: bool
    fatigue_language: str | None
    primary_bucket: Literal["posterior", "quad_knee", "upper_front", "upper_back", "cns"] | None
    secondary_bucket: Literal["posterior", "quad_knee", "upper_front", "upper_back", "cns"] | None
    eccentric_coefficient: float
    raw_load: float | None
    muscle_load: float | None
    tendon_load: float | None
    primary_muscle_load: float | None = None
    primary_tendon_load: float | None = None
    secondary_muscle_load: float | None = None
    secondary_tendon_load: float | None = None
    bucket_confidence: float


class TrainingExtractionResult(BaseModel):
    extraction_version: str
    session_date_inferred: bool
    duration_minutes: ExtractedValue
    avg_hr: ExtractedValue
    max_hr: ExtractedValue
    distance_km: ExtractedValue
    perceived_effort: ExtractedValue
    exercises: list[ExtractedExercise]
    cns_modifier: float
    overall_confidence: float
    confidence_per_bucket: dict[str, float]
    ambiguity_flags: list[str]
    cardiac_data: dict
    muscular_data: dict
    bucket_totals: dict[str, BucketTotal] = {}
    total_muscle_load: float = 0.0
    total_tendon_load: float = 0.0
    total_raw_load: float = 0.0



_SYSTEM_PROMPT = """\
You are a training load extraction engine. Given a workout note, extract structured data.

EXTRACTION RULES:
1. For every ExtractedValue field, provide:
   - value: the numeric/string value, or null if not mentioned
   - confidence: 0.0–1.0 (1.0 = explicitly stated, 0.5 = reasonably inferred, 0.0 = absent)
   - source: "explicit" if directly stated, "inferred" if reasonably deduced, "missing" if absent
   - inferred_from: the exact text snippet that led to inference (only when source="inferred", else null)

2. Normalise exercise names to canonical lowercase form:
   "RDLs" → "romanian deadlift", "BSS" → "bulgarian split squat", "OHP" → "overhead press", etc.

3. For primary_bucket, classify each exercise:
   - "posterior": posterior chain dominant (RDLs, deadlifts, hip hinges, glute work, nordic curls)
   - "quad_knee": quad/knee dominant (squats, lunges, leg press, split squats)
   - "upper_back": upper pull movements (rows, pull-ups, chin-ups, lat pulldown, ski erg)
   - "upper_front": upper push movements (bench press, overhead press, push-ups, dips)
   - "cns": Olympic lifts, carries, sleds, conditioning equipment (assault bike, rowing machine)
   Set secondary_bucket when an exercise meaningfully loads a second category (e.g. thruster is cns + quad_knee).
   Set bucket_confidence to 0.9 when clear, 0.6 when uncertain.
   Set eccentric_coefficient based on movement type: posterior 1.4–1.6, quad_knee 1.2–1.4, upper_back 1.1–1.2, upper_front 1.0–1.1, cns 1.0.

4. soreness_mentioned: true only when the note explicitly mentions soreness, DOMS, or pain for that exercise.
5. fatigue_language: direct quote indicating fatigue/difficulty, null if none.
6. session_date_inferred: true if date is not explicitly stated in the note.

7. Set raw_load, muscle_load, tendon_load to null — computed by the server after extraction.
8. Set cns_modifier to 1.0, confidence_per_bucket to {}, cardiac_data to {}, muscular_data to {}.
9. extraction_version: always output "1.0.0".

Output only valid JSON matching the schema. No preamble, no markdown, no explanation.
"""

_extraction_agent = make_agent(
    MODEL_GEMINI_FLASH,
    output_type=TrainingExtractionResult,
    name="calories.training_extraction",
    retries=2,
)


def calculate_raw_load(exercise: ExtractedExercise, user_weight_kg: float | None = None) -> float:
    """Compute raw training load for a single exercise.

    Priority: weighted (sets × reps × weight_kg) → time-based → distance-based →
    bodyweight (sets × reps × user_weight_kg).
    Returns 0 if insufficient data.
    """
    sets_val = exercise.sets.value
    reps_val = exercise.reps.value
    weight_val = exercise.weight_kg.value

    if (
        isinstance(sets_val, (int, float))
        and isinstance(reps_val, (int, float))
        and isinstance(weight_val, (int, float))
        and float(weight_val) > 0
    ):
        return float(sets_val) * float(reps_val) * float(weight_val)

    dur_val = exercise.duration_seconds.value
    if isinstance(dur_val, (int, float)) and float(dur_val) > 0:
        return float(dur_val) / 60.0 * TIME_LOAD_PER_MINUTE

    dist_val = exercise.distance_meters.value
    if isinstance(dist_val, (int, float)) and float(dist_val) > 0:
        return float(dist_val) / DISTANCE_LOAD_DIVISOR

    # Bodyweight fallback: use user's bodyweight as the load
    if (
        isinstance(sets_val, (int, float))
        and isinstance(reps_val, (int, float))
        and float(sets_val) > 0
        and float(reps_val) > 0
        and user_weight_kg is not None
        and user_weight_kg > 0
    ):
        return float(sets_val) * float(reps_val) * user_weight_kg

    return 0.0


def calculate_cns_modifier(
    exercises: list[ExtractedExercise],
    session_perceived_effort: float | None,
) -> float:
    """Calculate CNS stress modifier for the session.

    Base 1.0, capped at 1.5.
    """
    modifier = CNS_MODIFIER_BASE

    high_rpe_count = sum(
        1 for ex in exercises
        if isinstance(ex.rpe.value, (int, float)) and float(ex.rpe.value) >= CNS_HIGH_RPE_THRESHOLD
    )
    modifier += min(high_rpe_count, CNS_HIGH_RPE_MAX_COUNT) * CNS_HIGH_RPE_INCREMENT

    compound_posterior_quad = sum(
        1 for ex in exercises
        if ex.primary_bucket in ("posterior", "quad_knee")
    )
    if compound_posterior_quad > CNS_COMPOUND_EXERCISE_THRESHOLD:
        modifier += CNS_COMPOUND_INCREMENT

    if session_perceived_effort is not None and session_perceived_effort >= CNS_SESSION_PE_THRESHOLD:
        modifier += CNS_SESSION_PE_INCREMENT

    return min(modifier, CNS_MODIFIER_CAP)


def _apply_bucket_lookup(exercise: ExtractedExercise) -> None:
    name = exercise.exercise_name.lower().strip()
    if name in BUCKET_LOOKUP:
        entry = BUCKET_LOOKUP[name]
        exercise.primary_bucket = entry["bucket"]  # type: ignore[assignment]
        exercise.eccentric_coefficient = float(entry["eccentric"])  # type: ignore[arg-type]
        exercise.bucket_confidence = 1.0


def _calculate_loads(exercise: ExtractedExercise, user_weight_kg: float | None = None) -> None:
    raw = calculate_raw_load(exercise, user_weight_kg)
    exercise.raw_load = raw if raw > 0 else None
    muscle = raw * exercise.eccentric_coefficient if raw > 0 else None
    tendon = muscle * TENDON_LOAD_FRACTION if muscle is not None else None
    exercise.muscle_load = muscle
    exercise.tendon_load = tendon

    has_secondary = bool(exercise.secondary_bucket)
    if muscle is not None:
        if has_secondary:
            exercise.primary_muscle_load = muscle * PRIMARY_BUCKET_WEIGHT
            exercise.secondary_muscle_load = muscle * SECONDARY_BUCKET_WEIGHT
        else:
            exercise.primary_muscle_load = muscle
            exercise.secondary_muscle_load = 0.0
    if tendon is not None:
        if has_secondary:
            exercise.primary_tendon_load = tendon * PRIMARY_BUCKET_WEIGHT
            exercise.secondary_tendon_load = tendon * SECONDARY_BUCKET_WEIGHT
        else:
            exercise.primary_tendon_load = tendon
            exercise.secondary_tendon_load = 0.0


def _calculate_overall_confidence(extracted: TrainingExtractionResult) -> float:
    all_confidences: list[float] = []
    for field_name in ("duration_minutes", "avg_hr", "max_hr", "distance_km", "perceived_effort"):
        ev: ExtractedValue = getattr(extracted, field_name)
        all_confidences.append(ev.confidence)
    for ex in extracted.exercises:
        for field_name in ("sets", "reps", "weight_kg", "duration_seconds", "distance_meters", "rpe"):
            ev = getattr(ex, field_name)
            all_confidences.append(ev.confidence)
        all_confidences.append(ex.bucket_confidence)
    base_confidence = sum(all_confidences) / len(all_confidences) if all_confidences else 0.0
    ambiguity_penalty = min(len(extracted.ambiguity_flags) * AMBIGUITY_PENALTY_PER_FLAG, MAX_AMBIGUITY_PENALTY)
    return max(0.0, base_confidence - ambiguity_penalty)


def _calculate_confidence_per_bucket(exercises: list[ExtractedExercise]) -> dict[str, float]:
    bucket_conf_lists: dict[str, list[float]] = {}
    for ex in exercises:
        if ex.primary_bucket:
            bucket_conf_lists.setdefault(ex.primary_bucket, []).append(ex.bucket_confidence)
    return {b: sum(v) / len(v) for b, v in bucket_conf_lists.items()}


_ALL_ROLLUP_BUCKETS = ("posterior", "quad_knee", "upper", "cns")


def _normalize_rollup_bucket(bucket: str | None) -> str | None:
    if bucket in ("upper_front", "upper_back"):
        return "upper"
    return bucket


def _calculate_bucket_totals(exercises: list[ExtractedExercise]) -> dict[str, BucketTotal]:
    acc: dict[str, dict] = {
        b: {"muscle_load": 0.0, "tendon_load": 0.0, "exercise_count": 0, "rpe_vals": [], "conf_vals": []}
        for b in _ALL_ROLLUP_BUCKETS
    }

    for ex in exercises:
        rpe_val = ex.rpe.value
        rpe_ok = ex.rpe.source != "missing" and isinstance(rpe_val, (int, float))

        pb_key = _normalize_rollup_bucket(ex.primary_bucket)
        if pb_key and pb_key in acc:
            pb = acc[pb_key]
            pb["muscle_load"] += ex.primary_muscle_load or 0.0
            pb["tendon_load"] += ex.primary_tendon_load or 0.0
            pb["exercise_count"] += 1
            if rpe_ok:
                pb["rpe_vals"].append(float(rpe_val))  # type: ignore[arg-type]
            pb["conf_vals"].append(ex.bucket_confidence)

        sb_key = _normalize_rollup_bucket(ex.secondary_bucket)
        if sb_key and sb_key in acc:
            sb = acc[sb_key]
            sb["muscle_load"] += ex.secondary_muscle_load or 0.0
            sb["tendon_load"] += ex.secondary_tendon_load or 0.0
            sb["exercise_count"] += 1
            if rpe_ok:
                sb["rpe_vals"].append(float(rpe_val))  # type: ignore[arg-type]
            sb["conf_vals"].append(ex.bucket_confidence)

    return {
        b: BucketTotal(
            muscle_load=v["muscle_load"],
            tendon_load=v["tendon_load"],
            exercise_count=v["exercise_count"],
            avg_rpe=sum(v["rpe_vals"]) / len(v["rpe_vals"]) if v["rpe_vals"] else None,
            avg_confidence=sum(v["conf_vals"]) / len(v["conf_vals"]) if v["conf_vals"] else 0.0,
        )
        for b, v in acc.items()
    }


def _build_cardiac_data(extracted: TrainingExtractionResult) -> dict:
    return {
        "avg_hr": extracted.avg_hr.value,
        "max_hr": extracted.max_hr.value,
        "distance_km": extracted.distance_km.value,
        "duration_minutes": extracted.duration_minutes.value,
    }


def _build_muscular_data(exercises: list[ExtractedExercise]) -> dict[str, list[dict]]:
    muscular: dict[str, list[dict]] = {}
    for ex in exercises:
        bucket = ex.primary_bucket or "unknown"
        muscular.setdefault(bucket, []).append({
            "exercise": ex.exercise_name,
            "raw_load": ex.raw_load,
            "muscle_load": ex.muscle_load,
            "tendon_load": ex.tendon_load,
            "rpe": ex.rpe.value,
        })
    return muscular


async def extract_training_data(request: TrainingExtractionRequest) -> TrainingExtractionResult:
    extracted = await run_agent(
        _extraction_agent,
        step="training_extraction",
        model_name=MODEL_GEMINI_FLASH,
        user_prompt=request.note_content,
        instructions=_SYSTEM_PROMPT,
    )

    for exercise in extracted.exercises:
        _apply_bucket_lookup(exercise)
        _calculate_loads(exercise, request.user_weight_kg)

    extracted.total_muscle_load = sum(ex.muscle_load or 0.0 for ex in extracted.exercises)
    extracted.total_tendon_load = sum(ex.tendon_load or 0.0 for ex in extracted.exercises)
    extracted.total_raw_load = sum(ex.raw_load or 0.0 for ex in extracted.exercises)
    extracted.bucket_totals = _calculate_bucket_totals(extracted.exercises)

    pe_val = extracted.perceived_effort.value
    session_pe = float(pe_val) if isinstance(pe_val, (int, float)) else None
    extracted.cns_modifier = calculate_cns_modifier(extracted.exercises, session_pe)

    extracted.overall_confidence = _calculate_overall_confidence(extracted)
    extracted.confidence_per_bucket = _calculate_confidence_per_bucket(extracted.exercises)
    extracted.cardiac_data = _build_cardiac_data(extracted)
    extracted.muscular_data = _build_muscular_data(extracted.exercises)
    extracted.extraction_version = request.extraction_version
    return extracted
