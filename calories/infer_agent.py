from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import InferCaloriesResponse
from calories.prompts import build_infer_prompt


@lru_cache(maxsize=1)
def _infer_agent() -> Agent[None, InferCaloriesResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=InferCaloriesResponse, name="calories.infer", retries=2)


async def infer_food_note(previous_text: str, new_text: str) -> InferCaloriesResponse:
    messages = build_infer_prompt(previous_text, new_text)
    return await run_agent(
        _infer_agent(),
        step="infer",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )
