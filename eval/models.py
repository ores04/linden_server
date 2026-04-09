from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class FoodLogInput(BaseModel):
    text: str
    previous_text: str | None = None


class FoodLogOutput(BaseModel):
    kcal: float
    carbs_g: float
    fat_g: float
    protein_g: float
    route_used: Literal["infer_agent", "determine_agent", "search_agent", "clarify"]
    portion_assumptions: dict[str, str]
    confidence: float


class MacroGroundTruth(BaseModel):
    kcal: float
    carbs_g: float
    fat_g: float
    protein_g: float


class MacroTolerance(BaseModel):
    kcal: float = 30.0
    carbs_g: float = 5.0
    fat_g: float = 3.0
    protein_g: float = 3.0


class CaseMetadata(BaseModel):
    category: Literal["A", "B", "C", "D", "E", "F", "G"]
    ground_truth: MacroGroundTruth
    expected_route: str
    tolerance: MacroTolerance = MacroTolerance()
    notes: str = ""
