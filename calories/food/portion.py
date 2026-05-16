from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_ai import Agent

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent, run_agent
from calories.models import PortionEstimate
from calories.prompts import build_portion_prompt

PortionMode = Literal["singular", "compound"]


@lru_cache(maxsize=1)
def _portion_agent() -> Agent[None, PortionEstimate]:
    return make_agent(
        MODEL_GEMINI_FLASH_LITE,
        output_type=PortionEstimate,
        name="calories.food.portion",
        retries=2,
    )


_COMPOUND_PORTION_INSTRUCTIONS = (
    "Schätze das Gewicht in Gramm für die beschriebene Portion des Gerichts. "
    "Wenn keine Größenangabe vorhanden ist, nimm eine Standardportion an (ca. 300-400g für Hauptgerichte). "
    "Antworte NUR mit gültigem JSON nach diesem Schema: "
    '{"grams": number, "alcohol_units": number|null, '
    '"confidence": "low"|"medium"|"high", "reasoning": string} '
    "- confidence: 'high' bei expliziter Gramm-Angabe, 'medium' bei erkennbarer Portionsgröße, "
    "'low' wenn Standardportion angenommen wurde. "
    "- alcohol_units: Standarddrinks, wobei 1 Einheit = 10g reiner Alkohol. "
    "Beispiele: 1 Bier (330ml, 5%) = 1.3, 1 Glas Wein (150ml, 12%) = 1.4, "
    "1 Shot Spirituosen (40ml, 40%) = 1.3. Gib null zurück, wenn kein Alkohol vorkommt "
    "oder die Menge nicht mit angemessener Sicherheit bestimmbar ist."
)


def _build_compound_user_prompt(item: str, note_text: str | None) -> str:
    if not note_text:
        return item
    return (
        f'Original note: "{note_text}"\n'
        f'Target food item to estimate: "{item}"\n\n'
        "Schätze nur das Ziel-Lebensmittel. Nutze die Originalnotiz nur als Kontext, "
        "um zu verstehen, welcher Teil der Notiz gemeint ist."
    )


async def estimate_food_portion(
    item: str,
    mode: PortionMode,
    note_text: str | None = None,
) -> PortionEstimate:
    if mode == "compound":
        return await run_agent(
            _portion_agent(),
            step="food.portion.compound",
            model_name=MODEL_GEMINI_FLASH_LITE,
            user_prompt=_build_compound_user_prompt(item, note_text),
            instructions=_COMPOUND_PORTION_INSTRUCTIONS,
        )

    portion_msgs = build_portion_prompt(item, note_text=note_text)
    return await run_agent(
        _portion_agent(),
        step="food.portion.singular",
        model_name=MODEL_GEMINI_FLASH_LITE,
        user_prompt=portion_msgs[1]["content"],
        instructions=portion_msgs[0]["content"],
    )
