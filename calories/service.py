from typing import TypeVar

from fastapi import HTTPException
from pydantic import ValidationError

T = TypeVar("T")

from calories.models import (
    ClassifyResponse,
    DetermineCaloriesResponse,
    ExtractCaloriesResponse,
    FoodNutriResponse,
    InferCaloriesResponse,
    ProcessNoteRequest,
    WorkoutNutriResponse,
)
from calories.prompts import (
    build_classify_prompt,
    build_determine_prompt,
    build_extract_prompt,
    build_infer_prompt,
    build_search_prompt,
)
from calories.states import ProcessingState, StateContext
from calories.workout.agent import run_workout_agent
from log_events import ErrorEvent, LLMCallEvent, LLMResponseEvent, emit
from openrouter import GEMINI_FLASH_LITE, JSON_FORMAT, router_client


async def process_note(req: ProcessNoteRequest) -> FoodNutriResponse | WorkoutNutriResponse:
    ctx = StateContext(request=req)

    while ctx.state not in (ProcessingState.DONE, ProcessingState.ERROR):
        match ctx.state:
            case ProcessingState.CLASSIFYING:
                await _state_classify(ctx)
            case ProcessingState.FOOD_INFERRING:
                await _state_food_infer(ctx)
            case ProcessingState.FOOD_DETERMINING:
                await _state_food_determine(ctx)
            case ProcessingState.FOOD_SEARCHING:
                await _state_food_search(ctx)
            case ProcessingState.FOOD_EXTRACTING:
                await _state_food_extract(ctx)
            case ProcessingState.WORKOUT_PROCESSING:
                await _state_workout(ctx)

    if ctx.state == ProcessingState.ERROR:
        raise ctx.error  # type: ignore[misc]

    return ctx.result  # type: ignore[return-value]


# ── State handlers ─────────────────────────────────────────────────────────────

async def _state_classify(ctx: StateContext) -> None:
    raw = await _call_llm(
        coro=router_client.gemini_flash_lite(
            messages=build_classify_prompt(ctx.request.text),
            response_format=JSON_FORMAT,
        ),
        step="classify",
    )
    classify = _parse(raw, ClassifyResponse, step="classify", ctx=ctx)
    if classify is None:
        return
    ctx.input_class = classify.input_class
    if classify.input_class == "workout":
        ctx.transition_to(ProcessingState.WORKOUT_PROCESSING)
    elif ctx.request.previous_text is not None:
        ctx.transition_to(ProcessingState.FOOD_INFERRING)
    else:
        ctx.transition_to(ProcessingState.FOOD_DETERMINING)


async def _state_food_infer(ctx: StateContext) -> None:
    raw = await _call_llm(
        coro=router_client.gemini_flash_lite(
            messages=build_infer_prompt(ctx.request.previous_text, ctx.request.text),  # type: ignore[arg-type]
            response_format=JSON_FORMAT,
        ),
        step="infer",
    )
    infer = _parse(raw, InferCaloriesResponse, step="infer", ctx=ctx)
    if infer is None:
        return
    if (
        infer.can_infer
        and infer.calories is not None
        and infer.protein is not None
        and infer.fat is not None
        and infer.carbs is not None
    ):
        ctx.result = FoodNutriResponse(
            calories=infer.calories,
            protein=infer.protein,
            fat=infer.fat,
            carbs=infer.carbs,
            reasoning=infer.reasoning,
            source="inferred",
        )
        ctx.transition_to(ProcessingState.DONE)
    else:
        ctx.transition_to(ProcessingState.FOOD_DETERMINING)


async def _state_food_determine(ctx: StateContext) -> None:
    raw = await _call_llm(
        coro=router_client.gemini_flash_lite(
            messages=build_determine_prompt(ctx.request.text),
            response_format=JSON_FORMAT,
        ),
        step="determine",
    )
    determine = _parse(raw, DetermineCaloriesResponse, step="determine", ctx=ctx)
    if determine is None:
        return
    if (
        determine.can_determine
        and determine.calories is not None
        and determine.protein is not None
        and determine.fat is not None
        and determine.carbs is not None
    ):
        ctx.result = FoodNutriResponse(
            calories=determine.calories,
            protein=determine.protein,
            fat=determine.fat,
            carbs=determine.carbs,
            reasoning=determine.reasoning,
            source="direct",
        )
        ctx.transition_to(ProcessingState.DONE)
    else:
        ctx.search_query = determine.search_query or ctx.request.text
        ctx.transition_to(ProcessingState.FOOD_SEARCHING)


async def _state_food_search(ctx: StateContext) -> None:
    raw = await _call_llm(
        coro=router_client.perplexity_sonar(
            messages=build_search_prompt(ctx.search_query or ctx.request.text),
        ),
        step="search",
    )
    ctx.search_raw = raw
    ctx.transition_to(ProcessingState.FOOD_EXTRACTING)


async def _state_food_extract(ctx: StateContext) -> None:
    raw = await _call_llm(
        coro=router_client.gemini_flash_lite(
            messages=build_extract_prompt(ctx.request.text, ctx.search_raw or ""),
            response_format=JSON_FORMAT,
        ),
        step="extract",
    )
    extract = _parse(raw, ExtractCaloriesResponse, step="extract", ctx=ctx)
    if extract is None:
        return
    ctx.result = FoodNutriResponse(
        calories=extract.calories,
        protein=extract.protein,
        fat=extract.fat,
        carbs=extract.carbs,
        reasoning=extract.reasoning,
        source="search",
    )
    ctx.transition_to(ProcessingState.DONE)


async def _state_workout(ctx: StateContext) -> None:
    try:
        ctx.result = await run_workout_agent(
            text=ctx.request.text,
            weight_kg=ctx.request.user_weight_kg,
        )
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state=ProcessingState.WORKOUT_PROCESSING, detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
    ctx.transition_to(ProcessingState.DONE)


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _call_llm(coro, step: str) -> str:
    emit(LLMCallEvent(step=step, model=GEMINI_FLASH_LITE))
    try:
        result = await coro
        emit(LLMResponseEvent(step=step, finish_reason="stop"))
        return result
    except Exception as exc:
        emit(ErrorEvent(state=step, detail=str(exc)))
        raise HTTPException(status_code=502, detail=f"LLM provider error — {step}") from exc


def _parse(raw: str, model: type[T], *, step: str, ctx: StateContext) -> T | None:
    try:
        return model.model_validate_json(raw)
    except ValidationError:
        emit(ErrorEvent(state=step, detail=f"Unexpected response format: {raw}"))
        ctx.error = HTTPException(
            status_code=502,
            detail=f"LLM returned unexpected response format — {step}",
        )
        ctx.transition_to(ProcessingState.ERROR)
        return None
