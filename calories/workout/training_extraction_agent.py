from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from calories._agent_base import make_agent, run_agent
from calories.workout.models import SessionType

MODEL_GEMINI_FLASH = "openrouter:google/gemini-3-flash-preview"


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
    ambiguity_flags: list[str]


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
7. extraction_version: always output "1.0.0".

Output only valid JSON matching the schema. No preamble, no markdown, no explanation.
"""

_extraction_agent = make_agent(
    MODEL_GEMINI_FLASH,
    output_type=TrainingExtractionResult,
    name="calories.training_extraction",
    retries=2,
)


async def extract_training_data(request: TrainingExtractionRequest) -> TrainingExtractionResult:
    extracted = await run_agent(
        _extraction_agent,
        step="training_extraction",
        model_name=MODEL_GEMINI_FLASH,
        user_prompt=request.note_content,
        instructions=_SYSTEM_PROMPT,
    )
    extracted.extraction_version = request.extraction_version
    return extracted
