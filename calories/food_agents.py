from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from functools import lru_cache
from typing import cast

from pydantic_ai import Agent, RunContext

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, MODEL_PERPLEXITY_SONAR, make_agent, run_agent
from calories.models import (
    DetermineCaloriesResponse,
    ExtractCaloriesResponse,
    FoodComponent,
    InferCaloriesResponse,
    _MultiFoodToolResult,
)
from calories.prompts import build_determine_prompt, build_extract_prompt, build_infer_prompt, build_recipe_search_prompt, build_search_prompt


# ── Deps for the determine agent (side-channel for per-food components) ────────

@dataclass
class DetermineAgentDeps:
    components_sink: list[FoodComponent] = field(default_factory=list)


# ── Simple agents (no tools) ───────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _infer_agent() -> Agent[None, InferCaloriesResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=InferCaloriesResponse, name="calories.infer", retries=2)


@lru_cache(maxsize=1)
def _single_determine_agent() -> Agent[None, DetermineCaloriesResponse]:
    """No-tool version used inside the multi-food tool to prevent recursion."""
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=DetermineCaloriesResponse, name="calories.determine.single", retries=2)


@lru_cache(maxsize=1)
def _search_agent() -> Agent[None, str]:
    return make_agent(MODEL_PERPLEXITY_SONAR, output_type=str, name="calories.search", retries=1)


@lru_cache(maxsize=1)
def _extract_agent() -> Agent[None, ExtractCaloriesResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=ExtractCaloriesResponse, name="calories.extract", retries=2)


@lru_cache(maxsize=1)
def _recipe_search_agent() -> Agent[None, str]:
    return make_agent(MODEL_PERPLEXITY_SONAR, output_type=str, name="calories.recipe_search", retries=1)


# ── Determine agent WITH tool (module-level so @tool decorator works) ──────────

_determine_agent: Agent[DetermineAgentDeps, DetermineCaloriesResponse] = cast(
    Agent[DetermineAgentDeps, DetermineCaloriesResponse],
    cast(
        object,
        Agent(
            MODEL_GEMINI_FLASH_LITE,
            output_type=DetermineCaloriesResponse,
            name="calories.determine",
            retries=2,
            model_settings={"temperature": 0.0},
            instrument=True,
        ),
    ),
)


@_determine_agent.tool
async def multiple_clearly_defined_foods(
    ctx: RunContext[DetermineAgentDeps],
    items: list[str],
) -> _MultiFoodToolResult:
    """
    Use when the input lists two or more clearly-defined food items with explicit
    quantities (e.g. ['100g Haferflocken', '1 Banane']). Resolves each item in
    parallel using a sub-agent and returns aggregated totals.

    items: individual food strings, each self-contained with quantity and name.
    """
    async def _resolve_one(item: str) -> DetermineCaloriesResponse:
        messages = build_determine_prompt(item)
        # Use the no-tool agent to prevent infinite recursion
        return await run_agent(
            _single_determine_agent(),
            step="determine.sub",
            model_name=MODEL_GEMINI_FLASH_LITE,
            user_prompt=messages[1]["content"],
            instructions=messages[0]["content"],
        )

    results: list[DetermineCaloriesResponse] = list(
        await asyncio.gather(*[_resolve_one(item) for item in items])
    )

    components: list[FoodComponent] = []
    total_calories = 0
    total_protein = 0.0
    total_fat = 0.0
    total_carbs = 0.0

    for item, r in zip(items, results):
        cal = r.calories or 0
        pro = r.protein or 0.0
        fat = r.fat or 0.0
        car = r.carbs or 0.0
        total_calories += cal
        total_protein += pro
        total_fat += fat
        total_carbs += car
        components.append(FoodComponent(
            item=item,
            calories=cal,
            protein=pro,
            fat=fat,
            carbs=car,
            reasoning=r.reasoning,
        ))

    ctx.deps.components_sink.extend(components)

    return _MultiFoodToolResult(
        total_calories=total_calories,
        total_protein=round(total_protein, 1),
        total_fat=round(total_fat, 1),
        total_carbs=round(total_carbs, 1),
        per_item_summary="; ".join(f"{c.item}: {c.calories} kcal" for c in components),
    )


# ── Public agent call functions ────────────────────────────────────────────────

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
    deps = DetermineAgentDeps()
    result = await run_agent(
        _determine_agent,
        step="determine",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
        deps=deps,
    )
    if deps.components_sink:
        result.components = deps.components_sink
    return result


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


async def recipe_search_food_note(search_query: str) -> str:
    messages = build_recipe_search_prompt(search_query)
    return await run_agent(
        _recipe_search_agent(),
        step="recipe_search",
        model_name=MODEL_PERPLEXITY_SONAR,
        user_prompt=messages[0]["content"],
        instructions=(
            "Find a recipe for the dish and return ONLY the ingredient list for 1 serving "
            "in a simple format: one ingredient per line with quantity and name "
            "(e.g. '120g spaghetti', '2 eggs', '80g guanciale'). No prose, no steps."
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
