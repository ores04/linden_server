import logging

from fastapi import HTTPException
from pydantic import ValidationError

from openrouter import JSON_FORMAT, router_client
from calories.models import (
    DetermineCaloriesResponse,
    ExtractCaloriesResponse,
    InferCaloriesResponse,
    ProcessNoteRequest,
    ProcessNoteResponse,
)
from calories.prompts import (
    build_determine_prompt,
    build_extract_prompt,
    build_infer_prompt,
    build_search_prompt,
)

logger = logging.getLogger(__name__)


async def process_note(req: ProcessNoteRequest) -> ProcessNoteResponse:
    """
    Three-stage pipeline:
      1. (optional) Infer calories from an edit using Gemini.
      2. Determine calories directly using Gemini, or decide a search is needed.
      3. Search with Perplexity Sonar, then extract the result with Gemini.
    """

    # ── Stage 1: infer from edit ──────────────────────────────────────────────
    if req.previous_text is not None:
        raw = await _call_llm(
            coro=router_client.gemini_flash_lite(
                messages=build_infer_prompt(req.previous_text, req.text),
                response_format=JSON_FORMAT,
            ),
            step="infer",
        )
        infer = _parse(raw, InferCaloriesResponse, step="infer")
        if infer.can_infer and infer.calories is not None:
            return ProcessNoteResponse(
                calories=infer.calories,
                reasoning=infer.reasoning,
                source="inferred",
            )

    # ── Stage 2: direct determination ────────────────────────────────────────
    raw = await _call_llm(
        coro=router_client.gemini_flash_lite(
            messages=build_determine_prompt(req.text),
            response_format=JSON_FORMAT,
        ),
        step="determine",
    )
    determine = _parse(raw, DetermineCaloriesResponse, step="determine")
    if determine.can_determine and determine.calories is not None:
        return ProcessNoteResponse(
            calories=determine.calories,
            reasoning=determine.reasoning,
            source="direct",
        )

    # ── Stage 3: internet search fallback ────────────────────────────────────
    search_query = determine.search_query or req.text

    search_raw = await _call_llm(
        coro=router_client.perplexity_sonar(
            messages=build_search_prompt(search_query),
        ),
        step="search",
    )

    extract_raw = await _call_llm(
        coro=router_client.gemini_flash_lite(
            messages=build_extract_prompt(req.text, search_raw),
            response_format=JSON_FORMAT,
        ),
        step="extract",
    )
    extract = _parse(extract_raw, ExtractCaloriesResponse, step="extract")
    return ProcessNoteResponse(
        calories=extract.calories,
        reasoning=extract.reasoning,
        source="search",
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _call_llm(coro, step: str) -> str:
    """Await an LLM coroutine, converting provider errors to HTTP 502."""
    try:
        return await coro
    except Exception as exc:
        logger.exception("LLM provider error at step '%s'", step)
        raise HTTPException(status_code=502, detail=f"LLM provider error — {step}") from exc


def _parse[T](raw: str, model: type[T], step: str) -> T:
    """Parse a JSON string into a Pydantic model, converting schema mismatches to HTTP 502."""
    try:
        return model.model_validate_json(raw)
    except ValidationError as exc:
        logger.error("Unexpected LLM response format at step '%s': %s", step, raw)
        raise HTTPException(
            status_code=502,
            detail=f"LLM returned unexpected response format — {step}",
        ) from exc
