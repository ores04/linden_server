"""Stub implementation of run_food_pipeline.

Returns plausible but slightly off values so evaluators produce non-trivial scores.
Replace this module's import in runner.py when wiring in the real pipeline.
"""

from __future__ import annotations

import random

from eval.models import FoodLogInput, FoodLogOutput

# Deterministic-ish offset so scores vary per case
_OFFSETS: dict[str, dict[str, float]] = {
    "A_001": {"kcal": 15, "carbs_g": 3.0, "fat_g": 0.5, "protein_g": 1.0},
    "B_001": {"kcal": -60, "carbs_g": -8.0, "fat_g": 5.0, "protein_g": -6.0},
    "C_001": {"kcal": 5, "carbs_g": 0.2, "fat_g": -0.8, "protein_g": 0.5},
    "D_001": {"kcal": 80, "carbs_g": 7.0, "fat_g": -5.0, "protein_g": 3.0},
    "E_001": {"kcal": -40, "carbs_g": 6.0, "fat_g": -3.0, "protein_g": 2.0},
}

_ROUTE_MAP: dict[str, str] = {
    "A_001": "determine_agent",
    "B_001": "determine_agent",
    "C_001": "infer_agent",
    "D_001": "search_agent",
    "E_001": "determine_agent",
}

# Ground-truth anchors (matching cases.yaml) so offsets are applied correctly
_GT: dict[str, dict[str, float]] = {
    "A_001": {"kcal": 372, "carbs_g": 58.7, "fat_g": 7.0, "protein_g": 13.0},
    "B_001": {"kcal": 750, "carbs_g": 55.0, "fat_g": 35.0, "protein_g": 40.0},
    "C_001": {"kcal": 78, "carbs_g": 0.6, "fat_g": 5.3, "protein_g": 6.3},
    "D_001": {"kcal": 550, "carbs_g": 45.0, "fat_g": 30.0, "protein_g": 25.0},
    "E_001": {"kcal": 320, "carbs_g": 30.0, "fat_g": 15.0, "protein_g": 12.0},
}


def _infer_case_key(text: str, previous_text: str | None) -> str | None:
    """Crude heuristic to identify which stub case is being run."""
    if "Haferflocken" in text:
        return "A_001"
    if "Schnitzel" in text:
        return "B_001"
    if previous_text and "Eier" in previous_text:
        return "C_001"
    if "McDonald" in text or "Big Mac" in text:
        return "D_001"
    if "Vollkornbrot" in text:
        return "E_001"
    return None


async def run_food_pipeline(inp: FoodLogInput) -> FoodLogOutput:
    """Stub — returns slightly-off macro estimates without calling any real agents."""
    key = _infer_case_key(inp.text, inp.previous_text)

    if key and key in _GT:
        gt = _GT[key]
        off = _OFFSETS.get(key, {})
        kcal = gt["kcal"] + off.get("kcal", 0)
        carbs_g = gt["carbs_g"] + off.get("carbs_g", 0)
        fat_g = gt["fat_g"] + off.get("fat_g", 0)
        protein_g = gt["protein_g"] + off.get("protein_g", 0)
        route = _ROUTE_MAP.get(key, "determine_agent")
        portion_assumptions = (
            {"portion": "1 Standardportion (~150g)"} if key in ("B_001", "E_001") else {}
        )
    else:
        # Generic fallback for unknown inputs
        kcal = 400 + random.uniform(-50, 50)
        carbs_g = 45 + random.uniform(-10, 10)
        fat_g = 15 + random.uniform(-5, 5)
        protein_g = 20 + random.uniform(-5, 5)
        route = "determine_agent"
        portion_assumptions = {"portion": "1 Standardportion"}

    return FoodLogOutput(
        kcal=kcal,
        carbs_g=carbs_g,
        fat_g=fat_g,
        protein_g=protein_g,
        route_used=route,  # type: ignore[arg-type]
        portion_assumptions=portion_assumptions,
        confidence=0.75,
    )
