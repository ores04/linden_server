from fastapi import HTTPException

from calories.classify_agent import classify_note
from calories.food_agents import (
    determine_food_note,
    extract_food_note,
    infer_food_note,
    search_food_note,
)
from calories.water_agent import estimate_water_note
from calories.models import (
    FoodNutriResponse,
    ProcessNoteRequest,
    WaterNutriResponse,
    WorkoutNutriResponse,
)
from calories.states import ProcessingState, StateContext
from calories.workout.agent import run_workout_agent
from log_events import ErrorEvent, emit


async def process_note(req: ProcessNoteRequest) -> FoodNutriResponse | WorkoutNutriResponse | WaterNutriResponse:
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
            case ProcessingState.WATER_PROCESSING:
                await _state_water(ctx)

    if ctx.state == ProcessingState.ERROR:
        raise ctx.error  # type: ignore[misc]

    return ctx.result  # type: ignore[return-value]


# ── State handlers ─────────────────────────────────────────────────────────────

async def _state_classify(ctx: StateContext) -> None:
    classify = await classify_note(ctx.request.text)
    ctx.input_class = classify.input_class
    if classify.input_class == "workout":
        ctx.transition_to(ProcessingState.WORKOUT_PROCESSING)
    elif classify.input_class == "water":
        ctx.transition_to(ProcessingState.WATER_PROCESSING)
    elif ctx.request.previous_text is not None:
        ctx.transition_to(ProcessingState.FOOD_INFERRING)
    else:
        ctx.transition_to(ProcessingState.FOOD_DETERMINING)


async def _state_food_infer(ctx: StateContext) -> None:
    infer = await infer_food_note(ctx.request.previous_text or "", ctx.request.text)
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
    determine = await determine_food_note(ctx.request.text)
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
            components=determine.components,
        )
        ctx.transition_to(ProcessingState.DONE)
    else:
        ctx.search_query = determine.search_query or ctx.request.text
        ctx.transition_to(ProcessingState.FOOD_SEARCHING)


async def _state_food_search(ctx: StateContext) -> None:
    ctx.search_raw = await search_food_note(ctx.search_query or ctx.request.text)
    ctx.transition_to(ProcessingState.FOOD_EXTRACTING)


async def _state_food_extract(ctx: StateContext) -> None:
    extract = await extract_food_note(ctx.request.text, ctx.search_raw or "")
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
            age=ctx.request.user_age,
            sex=ctx.request.user_sex,
            height_cm=ctx.request.user_height_cm,
        )
    except HTTPException:
        raise
    except Exception as exc:
        emit(ErrorEvent(state=ProcessingState.WORKOUT_PROCESSING, detail=str(exc)))
        raise HTTPException(status_code=502, detail="Workout agent error") from exc
    ctx.transition_to(ProcessingState.DONE)


async def _state_water(ctx: StateContext) -> None:
    water = await estimate_water_note(ctx.request.text)
    ctx.result = WaterNutriResponse(
        amount_ml=water.amount_ml,
        reasoning=water.reasoning,
        source=water.source,
    )
    ctx.transition_to(ProcessingState.DONE)

