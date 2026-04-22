from __future__ import annotations

from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import ParsedNote
from calories.prompts import build_intake_prompt


@lru_cache(maxsize=1)
def _intake_agent() -> Agent[None, ParsedNote]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=ParsedNote,
        name="calories.intake",
        retries=2,
    )


async def parse_note(text: str, previous_text: str | None = None) -> ParsedNote:
    messages = build_intake_prompt(text, previous_text)
    return await run_agent(
        _intake_agent(),
        step="intake",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=messages[1]["content"],
        instructions=messages[0]["content"],
    )
