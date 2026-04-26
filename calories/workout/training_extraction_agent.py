from __future__ import annotations

from typing import Literal, cast

from fastapi import HTTPException
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.exceptions import UserError

from calories.workout.models import SessionType
from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH = "openrouter:google/gemini-2.5-flash-preview"
_MODEL_SETTINGS = {"temperature": 0.0}


class TrainingExtractionRequest(BaseModel):
    note_content: str
    session_type: SessionType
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


# Maps canonical exercise name → bucket and eccentric coefficient.
# Python post-processing applies this lookup; AI bucket assignments are used as fallback only.
BUCKET_LOOKUP: dict[str, dict[str, object]] = {
    # Posterior chain (eccentric 1.4–1.6)
    "romanian deadlift": {"bucket": "posterior", "eccentric": 1.5},
    "rdl": {"bucket": "posterior", "eccentric": 1.5},
    "deadlift": {"bucket": "posterior", "eccentric": 1.4},
    "good morning": {"bucket": "posterior", "eccentric": 1.5},
    "glute bridge": {"bucket": "posterior", "eccentric": 1.4},
    "hip thrust": {"bucket": "posterior", "eccentric": 1.5},
    "kettlebell swing": {"bucket": "posterior", "eccentric": 1.4},
    "back extension": {"bucket": "posterior", "eccentric": 1.5},
    "nordic curl": {"bucket": "posterior", "eccentric": 1.6},
    # Quad/knee dominant (eccentric 1.2–1.4)
    "squat": {"bucket": "quad_knee", "eccentric": 1.3},
    "front squat": {"bucket": "quad_knee", "eccentric": 1.3},
    "bulgarian split squat": {"bucket": "quad_knee", "eccentric": 1.4},
    "lunge": {"bucket": "quad_knee", "eccentric": 1.3},
    "leg press": {"bucket": "quad_knee", "eccentric": 1.2},
    "step up": {"bucket": "quad_knee", "eccentric": 1.3},
    "sled push": {"bucket": "quad_knee", "eccentric": 1.2},
    "wall ball": {"bucket": "quad_knee", "eccentric": 1.2},
    "burpee broad jump": {"bucket": "quad_knee", "eccentric": 1.2},
    "sandbag lunge": {"bucket": "quad_knee", "eccentric": 1.3},
    # Upper pull / back (eccentric 1.1–1.2)
    "pull up": {"bucket": "upper_back", "eccentric": 1.2},
    "pull-up": {"bucket": "upper_back", "eccentric": 1.2},
    "chin up": {"bucket": "upper_back", "eccentric": 1.2},
    "chin-up": {"bucket": "upper_back", "eccentric": 1.2},
    "row": {"bucket": "upper_back", "eccentric": 1.1},
    "lat pulldown": {"bucket": "upper_back", "eccentric": 1.1},
    "skierg": {"bucket": "upper_back", "eccentric": 1.0},
    "ski erg": {"bucket": "upper_back", "eccentric": 1.0},
    # Upper push / front (eccentric 1.0–1.1)
    "bench press": {"bucket": "upper_front", "eccentric": 1.1},
    "overhead press": {"bucket": "upper_front", "eccentric": 1.0},
    "push up": {"bucket": "upper_front", "eccentric": 1.0},
    "push-up": {"bucket": "upper_front", "eccentric": 1.0},
    "dip": {"bucket": "upper_front", "eccentric": 1.1},
    # CNS/full body (eccentric 1.0)
    "clean": {"bucket": "cns", "eccentric": 1.0},
    "snatch": {"bucket": "cns", "eccentric": 1.0},
    "thruster": {"bucket": "cns", "eccentric": 1.0},
    "farmers carry": {"bucket": "cns", "eccentric": 1.0},
    "farmer's carry": {"bucket": "cns", "eccentric": 1.0},
    "sled pull": {"bucket": "cns", "eccentric": 1.0},
    "rowing machine": {"bucket": "cns", "eccentric": 1.0},
    "assault bike": {"bucket": "cns", "eccentric": 1.0},
}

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

_extraction_agent = cast(
    Agent[None, TrainingExtractionResult],
    cast(
        object,
        Agent(  # type: ignore[arg-type]
            MODEL_GEMINI_FLASH,
            output_type=TrainingExtractionResult,
            name="calories.training_extraction",
            retries=2,
            model_settings=_MODEL_SETTINGS,
            system_prompt=_SYSTEM_PROMPT,
            instrument=True,
        ),
    ),
)


def calculate_raw_load(exercise: ExtractedExercise) -> float:
    """Compute raw training load for a single exercise.

    Priority: weighted (sets × reps × weight_kg) → time-based → distance-based.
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
        return float(dur_val) / 60.0 * 10.0

    dist_val = exercise.distance_meters.value
    if isinstance(dist_val, (int, float)) and float(dist_val) > 0:
        return float(dist_val) / 100.0

    return 0.0


def calculate_cns_modifier(
    exercises: list[ExtractedExercise],
    session_perceived_effort: float | None,
) -> float:
    """Calculate CNS stress modifier for the session.

    Base 1.0, capped at 1.5.
    """
    modifier = 1.0

    high_rpe_count = sum(
        1 for ex in exercises
        if isinstance(ex.rpe.value, (int, float)) and float(ex.rpe.value) >= 8
    )
    modifier += min(high_rpe_count, 3) * 0.1

    compound_posterior_quad = sum(
        1 for ex in exercises
        if ex.primary_bucket in ("posterior", "quad_knee")
    )
    if compound_posterior_quad > 3:
        modifier += 0.15

    if session_perceived_effort is not None and session_perceived_effort >= 8:
        modifier += 0.1

    return min(modifier, 1.5)


async def extract_training_data(request: TrainingExtractionRequest) -> TrainingExtractionResult:
    try:
        result = await _extraction_agent.run(request.note_content)
        extracted = result.output

        # Apply BUCKET_LOOKUP and calculate loads for each exercise
        for exercise in extracted.exercises:
            name = exercise.exercise_name.lower().strip()
            if name in BUCKET_LOOKUP:
                entry = BUCKET_LOOKUP[name]
                exercise.primary_bucket = entry["bucket"]  # type: ignore[assignment]
                exercise.eccentric_coefficient = float(entry["eccentric"])  # type: ignore[arg-type]
                exercise.bucket_confidence = 1.0

            raw = calculate_raw_load(exercise)
            exercise.raw_load = raw if raw > 0 else None
            exercise.muscle_load = raw * exercise.eccentric_coefficient if raw > 0 else None
            exercise.tendon_load = raw * exercise.eccentric_coefficient * 0.6 if raw > 0 else None

        # CNS modifier
        pe_val = extracted.perceived_effort.value
        session_pe = float(pe_val) if isinstance(pe_val, (int, float)) else None
        extracted.cns_modifier = calculate_cns_modifier(extracted.exercises, session_pe)

        # Overall confidence: weighted average of all ExtractedValue confidence fields
        all_confidences: list[float] = []
        for field_name in ("duration_minutes", "avg_hr", "max_hr", "distance_km", "perceived_effort"):
            ev: ExtractedValue = getattr(extracted, field_name)
            all_confidences.append(ev.confidence)
        for ex in extracted.exercises:
            for field_name in ("sets", "reps", "weight_kg", "duration_seconds", "distance_meters", "rpe"):
                ev = getattr(ex, field_name)
                all_confidences.append(ev.confidence)
            all_confidences.append(ex.bucket_confidence)
        extracted.overall_confidence = (
            sum(all_confidences) / len(all_confidences) if all_confidences else 0.0
        )

        # Confidence per bucket: average bucket_confidence of exercises in each bucket
        bucket_conf_lists: dict[str, list[float]] = {}
        for ex in extracted.exercises:
            if ex.primary_bucket:
                bucket_conf_lists.setdefault(ex.primary_bucket, []).append(ex.bucket_confidence)
        extracted.confidence_per_bucket = {
            b: sum(v) / len(v) for b, v in bucket_conf_lists.items()
        }

        # Cardiac data subset
        extracted.cardiac_data = {
            "avg_hr": extracted.avg_hr.value,
            "max_hr": extracted.max_hr.value,
            "distance_km": extracted.distance_km.value,
            "duration_minutes": extracted.duration_minutes.value,
        }

        # Muscular data: per-bucket exercise summaries
        muscular: dict[str, list[dict]] = {}
        for ex in extracted.exercises:
            bucket = ex.primary_bucket or "unknown"/
            muscular.setdefault(bucket, []).append({
                "exercise": ex.exercise_name,
                "raw_load": ex.raw_load,
                "muscle_load": ex.muscle_load,
                "tendon_load": ex.tendon_load,
                "rpe": ex.rpe.value,
            })
        extracted.muscular_data = muscular

        extracted.extraction_version = request.extraction_version
        return extracted

    except UserError as exc:
        emit(ErrorEvent(state="training_extraction", detail=str(exc)))
        raise HTTPException(status_code=500, detail="Training extraction agent configuration error") from exc
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="training_extraction", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Training extraction agent error") from exc
