from dataclasses import dataclass, field
from typing import Literal, cast

from fastapi import HTTPException
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import ModelRetry, UserError

from calories.models import WorkoutNutriResponse
from calories.workout.constants import get_met_value
from calories.workout.models import (
    CalorieEstimate,
    ParsedExercise,
    RecoveryDelta,
    WorkoutAgentFinalResponse,
)
from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH_LITE = "openrouter:google/gemini-3.1-flash-lite-preview"
_MODEL_SETTINGS = {"temperature": 0.0}
_DEFAULT_WEIGHT_KG = 70.0
_DEFAULT_AGE = 30


@dataclass
class WorkoutDeps:
    user_weight_kg: float | None
    user_age: int | None
    user_sex: Literal["male", "female"] | None
    user_height_cm: float | None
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
    d = ctx.deps
    weight_note = f"User weight: {d.user_weight_kg} kg." if d.user_weight_kg is not None else "User weight unknown — assume 70 kg."
    age_note = f"User age: {d.user_age}." if d.user_age is not None else "User age unknown."
    sex_note = f"User sex: {d.user_sex}." if d.user_sex is not None else "User sex unknown."
    height_note = f"User height: {d.user_height_cm} cm." if d.user_height_cm is not None else "User height unknown."
    return (
        "You are a sports science calorie estimator.\n\n"
        "RULES:\n"
        "1. Only handle 'running' and 'weight_training'. If the activity is anything else, "
        "set clarification_needed=true and ask a single focused question.\n"
        "2. Never infer or guess numeric values — always call a calculation tool. "
        "If required parameters for a tool are missing, set clarification_needed=true and ask "
        "exactly one focused question instead of calling the tool.\n"
        "3. Tool priority (use the first applicable):\n"
        "   a. avg_hr is present → calculate_hr_calories\n"
        "   b. sets + reps + load_kg are all present and activity is weight_training → calculate_volume_calories\n"
        "   c. duration_minutes is present → calculate_met_calories\n"
        "4. Always call calculate_recovery_macros after the calorie tool, using the midpoint "
        "of kcal_min and kcal_max as kcal_burned.\n"
        "5. Always tell the user which calculation method was used and why.\n"
        "6. Report calories as a range (kcal_min–kcal_max). Never give a single point value.\n"
        "7. Recovery output: protein and carbs only — do not mention fat.\n\n"
        f"User profile: {weight_note} {age_note} {sex_note} {height_note}"
    )


# ── Tools ──────────────────────────────────────────────────────────────────────

@_workout_agent.tool
async def calculate_met_calories(
    ctx: RunContext[WorkoutDeps],
    activity: str,
    intensity: str,
    duration_minutes: float,
    user_weight_kg: float | None = None,
) -> CalorieEstimate:
    """
    Estimate calories burned using the MET (metabolic equivalent) method.

    Use this tool when avg_hr is unavailable and only duration is known.
    activity must be 'running' or 'weight_training'.
    intensity must match a row in the MET_CONSTS table — e.g. 'zone1'–'zone5'
    for running, or 'low'/'moderate'/'high' for weight_training.
    Applies EPOC: ×1.06 for running, ×1.12 for weight_training.
    Confidence is low because MET is a population average.
    Returns a ±15% calorie range.
    """
    ctx.deps.tools_used.append("calculate_met_calories")
    weight = user_weight_kg or ctx.deps.user_weight_kg or _DEFAULT_WEIGHT_KG

    try:
        met = await get_met_value(activity, intensity)
    except ValueError as exc:
        raise ModelRetry(str(exc)) from exc

    epoc = 1.06 if activity == "running" else 1.12
    raw_kcal = met * weight * (duration_minutes / 60.0) * epoc

    return CalorieEstimate(
        kcal_min=round(raw_kcal * 0.85 / 5) * 5,
        kcal_max=round(raw_kcal * 1.15 / 5) * 5,
        method_used="met",
        confidence="low",
    )


@_workout_agent.tool
async def calculate_volume_calories(
    ctx: RunContext[WorkoutDeps],
    sets: int,
    reps: int,
    load_kg: float,
    exercise_name: str,
    user_weight_kg: float | None = None,
    rest_seconds: int = 90,
) -> CalorieEstimate:
    """
    Estimate calories burned during resistance training via the volume method.

    Use this tool when sets, reps, and load_kg are all known and the activity is
    weight_training. exercise_name is used for logging only.
    Formula: work_kcal = sets × reps × load_kg × 0.00011 × (body_weight / 70) × 1.12 (EPOC).
    Resting metabolic cost during rest periods is added on top.
    Confidence is medium — more precise than MET for lifting.
    Returns a ±15% calorie range.
    """
    ctx.deps.tools_used.append("calculate_volume_calories")
    weight = user_weight_kg or ctx.deps.user_weight_kg or _DEFAULT_WEIGHT_KG

    work_kcal = sets * reps * load_kg * 0.00011 * (weight / 70.0) * 1.12
    rest_kcal = (rest_seconds * sets / 3600.0) * 1.2 * weight / 60.0
    raw_kcal = work_kcal + rest_kcal

    return CalorieEstimate(
        kcal_min=round(raw_kcal * 0.85 / 5) * 5,
        kcal_max=round(raw_kcal * 1.15 / 5) * 5,
        method_used="volume",
        confidence="medium",
    )


@_workout_agent.tool
async def calculate_hr_calories(
    ctx: RunContext[WorkoutDeps],
    avg_hr: float,
    duration_minutes: float,
    user_weight_kg: float | None = None,
    user_age: int | None = None,
    user_sex: Literal["male", "female"] | None = None,
) -> CalorieEstimate:
    """
    Estimate calories burned using the Keytel (2005) heart-rate integration formula.

    Use this tool whenever avg_hr and duration_minutes are both available — it is
    the most accurate method. Falls back to deps for weight, age, and sex when not
    provided. When sex is unknown the male and female formulas are averaged.
    Confidence is high because HR directly reflects metabolic intensity.
    Returns a ±15% calorie range.
    """
    ctx.deps.tools_used.append("calculate_hr_calories")
    weight = user_weight_kg or ctx.deps.user_weight_kg or _DEFAULT_WEIGHT_KG
    age = user_age or ctx.deps.user_age or _DEFAULT_AGE
    sex = user_sex or ctx.deps.user_sex

    male_rate = (-55.0969 + 0.6309 * avg_hr + 0.1988 * weight + 0.2017 * age) / 4.184
    female_rate = (-20.4022 + 0.4472 * avg_hr - 0.1263 * weight + 0.074 * age) / 4.184

    if sex == "male":
        rate = male_rate
    elif sex == "female":
        rate = female_rate
    else:
        rate = (male_rate + female_rate) / 2.0

    # Clamp to a physiologically plausible floor (resting + light activity ≈ 3 kcal/min)
    rate = max(rate, 3.0)
    raw_kcal = rate * duration_minutes

    return CalorieEstimate(
        kcal_min=round(raw_kcal * 0.85 / 5) * 5,
        kcal_max=round(raw_kcal * 1.15 / 5) * 5,
        method_used="hr",
        confidence="high",
    )


@_workout_agent.tool
async def calculate_recovery_macros(
    ctx: RunContext[WorkoutDeps],
    modality: Literal["cardio", "resistance"],
    kcal_burned: int,
    user_weight_kg: float | None = None,
) -> RecoveryDelta:
    """
    Compute post-workout recovery protein and carbohydrate targets.

    Always call this tool after the calorie calculation tool, passing the midpoint
    of kcal_min and kcal_max as kcal_burned.
    Cardio profile:    carbs = kcal × 0.05 g,  protein = body_weight × 0.2 g
    Resistance profile: protein = body_weight × 0.4 g, carbs = kcal × 0.03 g
    Both values are rounded to the nearest 5 g.
    Returns protein and carbs only — fat is excluded.
    """
    ctx.deps.tools_used.append("calculate_recovery_macros")
    weight = user_weight_kg or ctx.deps.user_weight_kg or _DEFAULT_WEIGHT_KG

    if modality == "cardio":
        carbs_g = round(kcal_burned * 0.05 / 5) * 5
        protein_g = round(weight * 0.2 / 5) * 5
        reasoning = (
            f"Cardio profile: replenish glycogen with ~{carbs_g} g carbs "
            f"and support muscle repair with ~{protein_g} g protein."
        )
    else:
        protein_g = round(weight * 0.4 / 5) * 5
        carbs_g = round(kcal_burned * 0.03 / 5) * 5
        reasoning = (
            f"Resistance profile: prioritise muscle protein synthesis with "
            f"~{protein_g} g protein and restore glycogen with ~{carbs_g} g carbs."
        )

    return RecoveryDelta(protein_g=protein_g, carbs_g=carbs_g, reasoning=reasoning)


# ── Method selector (plain utility, not a tool) ───────────────────────────────

def select_calculation_method(exercise: ParsedExercise) -> str:
    """
    Return the preferred calculation method for the given parsed exercise.

    Priority: hr > volume (resistance with sets/reps/load) > met (duration only).
    Raises ValueError("insufficient_data") when none of the three are viable.
    """
    if exercise.avg_hr is not None and exercise.duration_minutes is not None:
        return "hr"
    if (
        exercise.modality == "resistance"
        and exercise.sets is not None
        and exercise.reps is not None
        and exercise.load_kg is not None
    ):
        return "volume"
    if exercise.duration_minutes is not None:
        return "met"
    raise ValueError("insufficient_data")


# ── Public entry point ─────────────────────────────────────────────────────────

async def run_workout_agent(
    text: str,
    weight_kg: float | None,
    age: int | None = None,
    sex: Literal["male", "female"] | None = None,
    height_cm: float | None = None,
) -> WorkoutNutriResponse:
    try:
        deps = WorkoutDeps(
            user_weight_kg=weight_kg,
            user_age=age,
            user_sex=sex,
            user_height_cm=height_cm,
        )
        result = await _workout_agent.run(text, deps=deps)
        r = result.output
        est = r.calorie_estimate
        rec = r.recovery_delta
        return WorkoutNutriResponse(
            kcal_min=est.kcal_min,
            kcal_max=est.kcal_max,
            method_used=est.method_used,
            confidence=est.confidence,
            protein_g=rec.protein_g,
            carbs_g=rec.carbs_g,
            recovery_reasoning=rec.reasoning,
            clarification_needed=r.clarification_needed,
            clarification_question=r.clarification_question,
            tools_used=deps.tools_used,
        )
    except UserError as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=500, detail="Workout agent configuration error") from exc
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state="workout_processing", detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
