from __future__ import annotations

from functools import lru_cache
from typing import TypeVar, cast

from fastapi import HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import UserError

from calories.models import (
    ClassifyResponse,
    DetermineCaloriesResponse,
    DetermineWaterResponse,
    ExtractCaloriesResponse,
    InferCaloriesResponse,
)
from calories.prompts import (
    build_classify_prompt,
    build_determine_prompt,
    build_extract_prompt,
    build_infer_prompt,
    build_search_prompt,
    build_water_prompt,
)
from log_events import ErrorEvent, LLMCallEvent, LLMResponseEvent, emit

MODEL_GEMINI_FLASH_LITE = "openrouter:google/gemini-3.1-flash-lite-preview"
MODEL_PERPLEXITY_SONAR = "openrouter:perplexity/sonar"
_MODEL_SETTINGS = {"temperature": 0.0}
T = TypeVar("T")


def _make_agent(model: str, *, output_type: object, name: str, retries: int) -> Agent[None, T]:
    raw_agent = cast(
        object,
        Agent(
            model,
            output_type=output_type,
            name=name,
            retries=retries,
            model_settings=_MODEL_SETTINGS,
            instrument=True,
        ),
    )
    return cast(
        Agent[None, T],
        raw_agent,
    )


@lru_cache(maxsize=1)
def _classify_agent() -> Agent[None, ClassifyResponse]:
    return _make_agent(MODEL_GEMINI_FLASH_LITE, output_type=ClassifyResponse, name="calories.classify", retries=2)


@lru_cache(maxsize=1)
def _infer_agent() -> Agent[None, InferCaloriesResponse]:
    return _make_agent(MODEL_GEMINI_FLASH_LITE, output_type=InferCaloriesResponse, name="calories.infer", retries=2)


@lru_cache(maxsize=1)
def _determine_agent() -> Agent[None, DetermineCaloriesResponse]:
    return _make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=DetermineCaloriesResponse,
        name="calories.determine",
        retries=2,
    )


@lru_cache(maxsize=1)
def _search_agent() -> Agent[None, str]:
    return _make_agent(MODEL_PERPLEXITY_SONAR, output_type=str, name="calories.search", retries=1)


@lru_cache(maxsize=1)
def _extract_agent() -> Agent[None, ExtractCaloriesResponse]:
    return _make_agent(MODEL_GEMINI_FLASH_LITE, output_type=ExtractCaloriesResponse, name="calories.extract", retries=2)


@lru_cache(maxsize=1)
def _water_agent() -> Agent[None, DetermineWaterResponse]:
    return _make_agent(MODEL_GEMINI_FLASH_LITE, output_type=DetermineWaterResponse, name="calories.water", retries=2)


async def _run_agent(
    agent: Agent[None, T],
    *,
    step: str,
    model_name: str,
    user_prompt: str,
    instructions: str | None = None,
) -> T:
    emit(LLMCallEvent(step=step, model=model_name))
    try:
        result = await agent.run(user_prompt, instructions=instructions)
    except UserError as exc:
        emit(ErrorEvent(state=step, detail=str(exc)))
        raise HTTPException(status_code=500, detail=f"LLM configuration error — {step}") from exc
    except Exception as exc:
        emit(ErrorEvent(state=step, detail=str(exc)))
        raise HTTPException(status_code=502, detail=f"LLM provider error — {step}") from exc

    emit(LLMResponseEvent(step=step, finish_reason="stop"))
    return cast(T, result.output)


async def classify_note(text: str) -> ClassifyResponse:
    messages = build_classify_prompt(text)
    return await _run_agent(
        _classify_agent(),
        step="classify",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


async def infer_food_note(previous_text: str, new_text: str) -> InferCaloriesResponse:
    messages = build_infer_prompt(previous_text, new_text)
    return await _run_agent(
        _infer_agent(),
        step="infer",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


async def determine_food_note(text: str) -> DetermineCaloriesResponse:
    messages = build_determine_prompt(text)
    return await _run_agent(
        _determine_agent(),
        step="determine",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


async def search_food_note(search_query: str) -> str:
    messages = build_search_prompt(search_query)
    return await _run_agent(
        _search_agent(),
        step="search",
        model_name=MODEL_PERPLEXITY_SONAR,
        user_prompt=messages[0]["content"],
        instructions=(
            "Search the web for nutritional information and return concise prose. "
            "Do not return JSON."
        ),
    )


async def extract_food_note(text: str, search_result: str) -> ExtractCaloriesResponse:
    messages = build_extract_prompt(text, search_result)
    return await _run_agent(
        _extract_agent(),
        step="extract",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


async def estimate_water_note(text: str) -> DetermineWaterResponse:
    messages = build_water_prompt(text)
    return await _run_agent(
        _water_agent(),
        step="water",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


