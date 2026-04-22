from __future__ import annotations

import asyncio
from functools import lru_cache

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import FoodComponent, NormedEstimate, PortionEstimate
from calories.prompts import build_compound_normed_prompt, build_portion_prompt
from calories.singular_agent import _portion_agent  # shared singleton


@lru_cache(maxsize=1)
def _compound_normed_agent() -> Agent[None, NormedEstimate]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=NormedEstimate,
        name="calories.compound.normed",
        retries=2,
    )


# Override instructions for portion estimation: default to one standard serving when no size cue.
_COMPOUND_PORTION_INSTRUCTIONS = (
    "Schätze das Gewicht in Gramm für die beschriebene Portion des Gerichts. "
    "Wenn keine Größenangabe vorhanden ist, nimm eine Standardportion an (ca. 300–400g für Hauptgerichte). "
    "Antworte NUR mit gültigem JSON nach diesem Schema: "
    '{"grams": number, "confidence": "low"|"medium"|"high", "reasoning": string} '
    "- confidence: 'high' bei expliziter Gramm-Angabe, 'medium' bei erkennbarer Portionsgröße, "
    "'low' wenn Standardportion angenommen wurde"
)


async def estimate_compound_item(item: str) -> FoodComponent:
    normed_msgs = build_compound_normed_prompt(item)
    portion_msgs = build_portion_prompt(item)

    normed, portion = await asyncio.gather(
        run_agent(
            _compound_normed_agent(),
            step="compound.normed",
            model_name=MODEL_GEMINI_FLASH_LITE,
            user_prompt=normed_msgs[1]["content"],
            instructions=normed_msgs[0]["content"],
        ),
        run_agent(
            _portion_agent(),
            step="compound.portion",
            model_name=MODEL_GEMINI_FLASH_LITE,
            user_prompt=portion_msgs[1]["content"],
            instructions=_COMPOUND_PORTION_INSTRUCTIONS,
        ),
    )

    factor = portion.grams / 100.0
    return FoodComponent(
        item=item,
        calories=round(normed.calories_per_100g * factor),
        protein=round(normed.protein_per_100g * factor, 1),
        fat=round(normed.fat_per_100g * factor, 1),
        carbs=round(normed.carbs_per_100g * factor, 1),
        reasoning=f"{normed.reasoning}; {portion.reasoning}",
        source="compound",
    )
