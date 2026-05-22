from __future__ import annotations

from functools import lru_cache
from typing import Any, TypeVar, cast

import logfire
from fastapi import HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import UserError

from log_events import ErrorEvent, emit

MODEL_GEMINI_FLASH_LITE = "openrouter:google/gemini-3.1-flash-lite-preview"
MODEL_PERPLEXITY_SONAR = "openrouter:perplexity/sonar"
_MODEL_SETTINGS = {"temperature": 0.0}
T = TypeVar("T")


def make_agent(model: str, *, output_type: object, name: str, retries: int) -> Agent[None, T]:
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
    return cast(Agent[None, T], raw_agent)


async def run_agent(
    agent: Agent[Any, T],
    *,
    step: str,
    model_name: str,
    user_prompt: str,
    instructions: str | None = None,
    deps: Any = None,
) -> T:
    try:
        result = await agent.run(user_prompt, instructions=instructions, deps=deps)
    except UserError as exc:
        emit(ErrorEvent(state=step, detail=str(exc)))
        raise HTTPException(status_code=500, detail=f"LLM configuration error — {step}") from exc
    except Exception as exc:
        emit(ErrorEvent(state=step, detail=str(exc)))
        raise HTTPException(status_code=502, detail=f"LLM provider error — {step}") from exc

    output = result.output
    logfire.info(
        "agent_result {step}",
        step=step,
        output=output.model_dump() if hasattr(output, "model_dump") else str(output),
    )
    return cast(T, output)
