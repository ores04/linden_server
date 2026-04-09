from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import ClassifyResponse
from calories.prompts import build_classify_prompt


@lru_cache(maxsize=1)
def _classify_agent() -> Agent[None, ClassifyResponse]:
    return make_agent(MODEL_GEMINI_FLASH_LITE, output_type=ClassifyResponse, name="calories.classify", retries=2)


async def classify_note(text: str) -> ClassifyResponse:
    messages = build_classify_prompt(text)
    return await run_agent(
        _classify_agent(),
        step="classify",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )
