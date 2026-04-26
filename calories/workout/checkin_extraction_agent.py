from __future__ import annotations

from typing import cast

from fastapi import HTTPException
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.exceptions import UserError

from calories.workout.training_extraction_agent import ExtractedValue
from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH = "openrouter:google/gemini-2.5-flash-preview"
_MODEL_SETTINGS = {"temperature": 0.0}


class CheckinExtractionResult(BaseModel):
    extraction_version: str
    checkin_date_inferred: bool
    sleep_hours: ExtractedValue
    sleep_quality: ExtractedValue       # 1–10 scale
    mood: ExtractedValue                # 1–10 scale
    energy_level: ExtractedValue        # 1–10 scale
    subjective_fatigue: dict[str, ExtractedValue]  # keys: posterior, quad, upper, cns, overall
    injury_flags: list[dict]            # {region: str, severity: 1-5, description: str}
    overall_confidence: float
    ambiguity_flags: list[str]


_SYSTEM_PROMPT = """\
You are a morning readiness check-in extraction engine. Given a note about how someone is feeling,
extract structured subjective readiness data.

EXTRACTION RULES:
For every ExtractedValue field:
- value: numeric value or null if not mentioned
- confidence: 0.0–1.0 (1.0 = explicitly stated, 0.5 = reasonably inferred, 0.0 = absent)
- source: "explicit" if directly stated, "inferred" if deduced from language, "missing" if absent
- inferred_from: exact quote from the text that led to inference (only when source="inferred", else null)

SLEEP QUALITY MAPPING (1–10 scale):
- "terrible", "awful", "no sleep", "couldn't sleep" → 1–2
- "poor", "bad", "restless", "broken sleep" → 3–4
- "ok", "fine", "alright", "decent", "not bad" → 5–6
- "good", "well", "solid", "slept well" → 7–8
- "great", "amazing", "perfect", "excellent" → 9–10

MOOD MAPPING (1–10 scale):
- Negative language (anxious, depressed, awful, terrible) → 1–3
- Below average (not great, meh, low, tired mood) → 4–5
- Neutral (ok, fine, alright) → 5–6
- Positive (good, happy, motivated) → 7–8
- Very positive (great, excellent, amazing) → 9–10

ENERGY LEVEL MAPPING (1–10 scale):
- Exhausted, drained, no energy → 1–3
- Sluggish, tired, low → 4–5
- Ok, moderate → 5–6
- Good, energized → 7–8
- Very energized, great → 9–10

SUBJECTIVE FATIGUE (subjective_fatigue field):
Extract fatigue scores (1–10) for these exact keys: posterior, quad, upper, cns, overall.
Any mention of soreness, heaviness, tightness, or stiffness in a body region maps to:
- posterior: glutes, hamstrings, lower back, hip
- quad: quads, knees, front of thigh
- upper: shoulders, chest, arms, lats, back (upper)
- cns: general exhaustion, head, brain fog, nervous system fatigue
- overall: general tiredness without specifying region
Severity by language: light mention → 3–4, moderate ("sore", "tight") → 5–6, strong ("very sore", "heavy") → 7–8, severe ("can't move", "really painful") → 9–10.
If a region is not mentioned: value=null, source="missing", confidence=0.0.

INJURY FLAGS (injury_flags field):
List any mentions of pain, injury, or discomfort as objects with:
- region: body part described
- severity: 1–5 (1=minor tightness, 3=moderate pain affecting movement, 5=unable to train)
- description: brief description from the note
Return [] if no injuries mentioned.

checkin_date_inferred: true if the date is not explicitly stated in the note.
extraction_version: always output "1.0.0".
overall_confidence: your best estimate of extraction quality (0.0–1.0).

Output only valid JSON matching the schema. No preamble, no markdown, no explanation.
"""

_checkin_agent = cast(
    Agent[None, CheckinExtractionResult],
    cast(
        object,
        Agent(  # type: ignore[arg-type]
            MODEL_GEMINI_FLASH,
            output_type=CheckinExtractionResult,
            name="calories.checkin_extraction",
            retries=2,
            model_settings=_MODEL_SETTINGS,
            system_prompt=_SYSTEM_PROMPT,
            instrument=True,
        ),
    ),
)


async def extract_checkin_data(note_content: str) -> CheckinExtractionResult:
    try:
        result = await _checkin_agent.run(note_content)
        return result.output
    except UserError as exc:
        emit(ErrorEvent(state="checkin_extraction", detail=str(exc)))
        raise HTTPException(status_code=500, detail="Check-in extraction agent configuration error") from exc
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="checkin_extraction", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Check-in extraction agent error") from exc
