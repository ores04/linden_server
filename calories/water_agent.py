from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import DetermineWaterResponse
from calories.prompts import build_water_prompt


@lru_cache(maxsize=1)
def _water_agent() -> Agent[None, DetermineWaterResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=DetermineWaterResponse, name="calories.water", retries=2)


async def estimate_water_note(text: str) -> DetermineWaterResponse:
    messages = build_water_prompt(text)
    return await run_agent(
        _water_agent(),
        step="water",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )
