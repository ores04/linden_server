from typing import cast

from fastapi import HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import UserError

from calories.workout.models import SessionClassification
from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH_LITE = "openrouter:google/gemini-3.1-flash-lite-preview"

_SESSION_SYSTEM_PROMPT = """\
You are a workout session classifier. Given a free-text description of a physical activity,
classify it into exactly one of the following session types:

- gym: Weight training, strength work, powerlifting, CrossFit, bodybuilding, resistance machines
- run: Running, jogging, trail running, intervals on foot, treadmill
- bike: Cycling (road, MTB, gravel, indoor, Zwift, spin class)
- swim: Swimming laps, open water, triathlon swim leg
- hike: Hiking, trekking, walking for recreation or fitness
- row: Rowing machine (erg), on-water rowing, kayaking
- hyrox_race_simulation: Hyrox-style sessions — functional stations (sled push/pull, farmers carry,
  sandbag lunges, wall balls, burpee box jumps, ski erg, rowing) combined with running
- yoga: Yoga, pilates, barre, stretching, flexibility work, mobility sessions
- sports: Team or racket sports (football, basketball, tennis, squash, badminton, volleyball, etc.)
- rest: Rest day, active recovery, light walk, foam rolling only
- mixed: Two or more distinct modalities clearly described (e.g. "45 min run + 30 min weights")
- checkin: Morning readiness or check-in note with no active training; may report sleep quality,
  mood, energy level, soreness, or injury status without describing a workout session
- other: Genuinely unrecognisable or ambiguous

Rules:
1. Pick ONE type — the dominant modality when the note is mostly one thing.
2. Use "mixed" only when two or more distinct categories are explicitly described with similar emphasis.
3. Use "other" only when the text is truly unrecognisable.
4. Set confidence "high" when unambiguous, "medium" when mostly clear, "low" when guessing.
"""

_classifier_agent = cast(
    Agent[None, SessionClassification],
    cast(
        object,
        Agent(  # type: ignore[arg-type]
            MODEL_GEMINI_FLASH_LITE,
            output_type=SessionClassification,
            name="calories.session_classifier",
            retries=2,
            model_settings={"temperature": 0.0},
            system_prompt=_SESSION_SYSTEM_PROMPT,
            instrument=True,
        ),
    ),
)


async def classify_session(text: str) -> SessionClassification:
    try:
        result = await _classifier_agent.run(text)
        return result.output
    except UserError as exc:
        emit(ErrorEvent(state="session_classification", detail=str(exc)))
        raise HTTPException(status_code=500, detail="Session classifier configuration error") from exc
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="session_classification", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Session classifier error") from exc
