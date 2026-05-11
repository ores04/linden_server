from __future__ import annotations

from functools import lru_cache

from fastapi import HTTPException
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.exceptions import UserError

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent
from calories.process_image.models import ProcessImageResponse
from log_events import ErrorEvent, LLMCallEvent, LLMResponseEvent, emit

_STEP = "process_image"

_INSTRUCTIONS = """\
You are a food-image analyst. Examine the provided image and return a JSON object
matching the schema.

DECISION RULE — set is_recipe=true if the image is primarily text (a recipe card,
screenshot of a recipe website, handwritten recipe, nutritional label, or ingredient
list). Set is_recipe=false if the image shows actual food, a dish, a plate, or
ingredients laid out visually.

Fields:
- is_recipe: true for text-based recipes, false for photos of actual food.
- portion_size: when is_recipe=false, estimate how much of the meal is visible /
  consumed (e.g. "1 slice", "300g", "half a plate"). Use null only when genuinely
  impossible to estimate. When is_recipe=true, always set to null — the user will
  define their portion separately.
- items: each ingredient or food component with its own size.
  - size: the quantity of that specific ingredient (e.g. "200g", "2 eggs",
    "1 cup"). Use null only when genuinely impossible to estimate.

Return only the structured output. Do not add commentary.\
"""


@lru_cache(maxsize=1)
def _image_agent() -> Agent[None, ProcessImageResponse]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=ProcessImageResponse,
        name="calories.process_image",
        retries=2,
    )


async def analyse_food_image(image_bytes: bytes, content_type: str) -> ProcessImageResponse:
    binary = BinaryContent(data=image_bytes, media_type=content_type)
    emit(LLMCallEvent(step=_STEP, model=MODEL_GEMINI_FLASH_LITE))
    try:
        result = await _image_agent().run(
            [binary, "Analyse this food image."],
            instructions=_INSTRUCTIONS,
        )
    except UserError as exc:
        emit(ErrorEvent(state=_STEP, detail=str(exc)))
        raise HTTPException(status_code=500, detail=f"LLM configuration error — {_STEP}") from exc
    except Exception as exc:
        emit(ErrorEvent(state=_STEP, detail=str(exc)))
        raise HTTPException(status_code=502, detail=f"LLM provider error — {_STEP}") from exc
    emit(LLMResponseEvent(step=_STEP, finish_reason="stop"))
    return result.output
