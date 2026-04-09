from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, MODEL_PERPLEXITY_SONAR, make_agent, run_agent
from calories.models import DetermineCaloriesResponse, ExtractCaloriesResponse, InferCaloriesResponse
from calories.prompts import build_determine_prompt, build_extract_prompt, build_infer_prompt, build_search_prompt


@lru_cache(maxsize=1)
def _infer_agent() -> Agent[None, InferCaloriesResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=InferCaloriesResponse, name="calories.infer", retries=2)


@lru_cache(maxsize=1)
def _determine_agent() -> Agent[None, DetermineCaloriesResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=DetermineCaloriesResponse, name="calories.determine", retries=2)


@lru_cache(maxsize=1)
def _search_agent() -> Agent[None, str]:
    return make_agent(MODEL_PERPLEXITY_SONAR, output_type=str, name="calories.search", retries=1)


@lru_cache(maxsize=1)
def _extract_agent() -> Agent[None, ExtractCaloriesResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=ExtractCaloriesResponse, name="calories.extract", retries=2)


async def infer_food_note(previous_text: str, new_text: str) -> InferCaloriesResponse:
    messages = build_infer_prompt(previous_text, new_text)
    return await run_agent(
        _infer_agent(),
        step="infer",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


async def determine_food_note(text: str) -> DetermineCaloriesResponse:
    messages = build_determine_prompt(text)
    return await run_agent(
        _determine_agent(),
        step="determine",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )


async def search_food_note(search_query: str) -> str:
    messages = build_search_prompt(search_query)
    return await run_agent(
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
    return await run_agent(
        _extract_agent(),
        step="extract",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )
