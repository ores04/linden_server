from dataclasses import dataclass, field
from typing import cast

from fastapi import HTTPException
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import ModelRetry, UserError

from calories.models import WorkoutNutriResponse
from calories.workout.models import WorkoutAgentFinalResponse
from calories.workout.tools import (
    _calculate_cycling_calories,
    _calculate_running_calories,
    _calculate_strength_training_calories,
)
from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH_LITE = "openrouter:google/gemini-3.1-flash-lite-preview"
_MODEL_SETTINGS = {"temperature": 0.0}


@dataclass
class WorkoutDeps:
    weight_kg: float | None
    tools_used: list[str] = field(default_factory=list)


WorkoutAgent = Agent[WorkoutDeps, WorkoutAgentFinalResponse]

_workout_agent = cast(
    WorkoutAgent,
    cast(
        object,
        Agent(  # type: ignore[arg-type]
            MODEL_GEMINI_FLASH_LITE,
            output_type=WorkoutAgentFinalResponse,
            name="calories.workout",
            retries=2,
            model_settings=_MODEL_SETTINGS,
            instrument=True,
        ),
    ),
)


@_workout_agent.system_prompt(dynamic=True)
def _workout_system_prompt(ctx: RunContext[WorkoutDeps]) -> str:
    weight_note = (
        f"User weight: {ctx.deps.weight_kg} kg."
        if ctx.deps.weight_kg is not None
        else "User weight unknown; use 70 kg as default."
    )
    return (
        "You are a fitness calorie calculator. Your task is to estimate calories BURNED "
        "(not consumed) by the described workout. Use the provided tools to calculate "
        f"accurately.\n{weight_note}\n"
        "After using the appropriate tool(s), respond ONLY with valid JSON:\n"
        '{"calories_burned": integer, "reasoning": string, '
        '"source": "calculated" | "estimated", "exercise_type": string, '
        '"duration_minutes": integer | null}\n'
        "- source: 'calculated' if you used a tool, 'estimated' if you had to guess\n"
        "- exercise_type: e.g. 'running', 'cycling', 'strength_training'\n"
        "- reasoning: one sentence explaining the result"
    )


def _resolve_weight(ctx: RunContext[WorkoutDeps], weight_kg: float | None) -> float:
    return weight_kg if weight_kg is not None else (ctx.deps.weight_kg if ctx.deps.weight_kg is not None else 70.0)


@_workout_agent.tool
def calculate_running_calories(
    ctx: RunContext[WorkoutDeps],
    duration_minutes: float,
    zone: int,
    weight_kg: float | None = None,
) -> dict:
    if duration_minutes <= 0:
        raise ModelRetry("duration_minutes must be greater than zero")
    if zone < 1 or zone > 5:
        raise ModelRetry("zone must be between 1 and 5")
    ctx.deps.tools_used.append("calculate_running_calories")
    return _calculate_running_calories(
        duration_minutes=duration_minutes,
        zone=zone,
        weight_kg=_resolve_weight(ctx, weight_kg),
    )


@_workout_agent.tool
def calculate_cycling_calories(
    ctx: RunContext[WorkoutDeps],
    duration_minutes: float,
    zone: int,
    weight_kg: float | None = None,
) -> dict:
    if duration_minutes <= 0:
        raise ModelRetry("duration_minutes must be greater than zero")
    if zone < 1 or zone > 5:
        raise ModelRetry("zone must be between 1 and 5")
    ctx.deps.tools_used.append("calculate_cycling_calories")
    return _calculate_cycling_calories(
        duration_minutes=duration_minutes,
        zone=zone,
        weight_kg=_resolve_weight(ctx, weight_kg),
    )


@_workout_agent.tool
def calculate_strength_training_calories(
    ctx: RunContext[WorkoutDeps],
    duration_minutes: float,
    intensity: str = "moderate",
    weight_kg: float | None = None,
) -> dict:
    if duration_minutes <= 0:
        raise ModelRetry("duration_minutes must be greater than zero")
    if intensity not in {"light", "moderate", "heavy"}:
        raise ModelRetry("intensity must be 'light', 'moderate', or 'heavy'")
    ctx.deps.tools_used.append("calculate_strength_training_calories")
    return _calculate_strength_training_calories(
        duration_minutes=duration_minutes,
        intensity=intensity,  # type: ignore[arg-type]
        weight_kg=_resolve_weight(ctx, weight_kg),
    )


async def run_workout_agent(text: str, weight_kg: float | None) -> WorkoutNutriResponse:
    try:
        deps = WorkoutDeps(weight_kg=weight_kg)
        result = await _workout_agent.run(text, deps=deps)
        return WorkoutNutriResponse(**result.output.model_dump(), tools_used=deps.tools_used)
    except UserError as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=500, detail="Workout agent configuration error") from exc
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
