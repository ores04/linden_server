from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

from pydantic_ai import Agent, RunContext

from calories.workout.models import WorkoutAgentFinalResponse
from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH_LITE = "openrouter:google/gemini-3.1-flash-lite-preview"
_MODEL_SETTINGS = {"temperature": 0.0}


@dataclass
class FallbackDeps:
    weight_kg: float | None
    age: int | None
    sex: Literal["male", "female"] | None


_fallback_agent = cast(
    Agent[FallbackDeps, WorkoutAgentFinalResponse],
    cast(
        object,
        Agent(
            MODEL_GEMINI_FLASH_LITE,
            output_type=WorkoutAgentFinalResponse,
            name="calories.workout.fallback",
            retries=2,
            model_settings=_MODEL_SETTINGS,
            instrument=True,
        ),
    ),
)


@_fallback_agent.system_prompt(dynamic=True)
def _system_prompt(ctx: RunContext[FallbackDeps]) -> str:
    d = ctx.deps
    weight = f"{d.weight_kg} kg" if d.weight_kg is not None else "unknown (assume 70 kg)"
    age = str(d.age) if d.age is not None else "unknown (assume 30)"
    sex = d.sex if d.sex is not None else "unknown (average male and female)"
    return (
        "You are a sports science calorie estimator operating in fallback mode.\n"
        "Estimate calories burned and recovery macros directly from the workout description.\n\n"
        "APPROACH:\n"
        "1. Identify the activity type and intensity from language cues (easy/hard/max, pace, HR, RPE, loads).\n"
        "2. Estimate duration from explicit time, sets×reps×rest, or distance÷typical pace.\n"
        "3. Pick a MET value:\n"
        "   - Light (walking, gentle yoga): MET 2–3\n"
        "   - Moderate cardio (easy jog, cycling ~15 km/h): MET 5–7\n"
        "   - Vigorous cardio (tempo run, hard cycling): MET 8–11\n"
        "   - Resistance training: MET 3–6\n"
        "   - HIIT/mixed: MET 6–10\n"
        "4. kcal = MET × weight_kg × (duration_min / 60). Output ±20% range rounded to nearest 5.\n"
        "5. Recovery macros:\n"
        "   - Cardio/mixed: recovery_carbs_g ≈ kcal × 0.05, protein_g ≈ weight_kg × 0.2\n"
        "   - Resistance: protein_g ≈ weight_kg × 0.4, recovery_carbs_g ≈ kcal × 0.03\n"
        "   (round to nearest 5; use weight_kg=70 if unknown)\n"
        "6. Always set method_used='llm', confidence='low'.\n"
        "7. Always set clarification_needed=false — produce a best-effort estimate, never ask for clarification.\n\n"
        f"User: weight={weight}, age={age}, sex={sex}"
    )


async def run_fallback_agent(
    text: str,
    weight_kg: float | None,
    age: int | None = None,
    sex: Literal["male", "female"] | None = None,
) -> WorkoutAgentFinalResponse:
    deps = FallbackDeps(weight_kg=weight_kg, age=age, sex=sex)
    result = await _fallback_agent.run(text, deps=deps)
    output = result.output
    # Enforce fallback markers in case model output differs
    output.calorie_estimate.method_used = "llm"
    output.calorie_estimate.confidence = "low"
    return output
