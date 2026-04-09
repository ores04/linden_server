from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field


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


# ---------------------------------------------------------------------------
# NutriBench / case-generation models
# ---------------------------------------------------------------------------


class NutribenchRecord(BaseModel):
    meal_description: str
    carb: Optional[float] = None
    fat: Optional[float] = None
    protein: Optional[float] = None
    energy: Optional[float] = None
    country: str = "USA"


class NullableMacroGroundTruth(BaseModel):
    kcal: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    protein_g: Optional[float] = None


class AdaptedCaseMetadata(BaseModel):
    category: Literal["A", "B", "C", "D", "E", "F", "G"]
    expected_route: str
    ground_truth: NullableMacroGroundTruth = Field(default_factory=NullableMacroGroundTruth)
    tolerance: MacroTolerance = Field(default_factory=MacroTolerance)
    notes: str = ""


class LLMAdaptResult(BaseModel):
    """Structured output returned by the LLM adaptation step."""

    text: str
    previous_text: Optional[str] = None
    category: Literal["A", "B", "C", "D", "E", "F", "G"]
    expected_route: str = "determine_agent"
    tolerance: MacroTolerance = Field(default_factory=MacroTolerance)
    notes: str = ""


class AdaptedCase(BaseModel):
    name: str = ""
    source: str
    inputs: FoodLogInput
    expected_output: None = None
    metadata: AdaptedCaseMetadata


def validate_cases_yaml(path: str) -> None:
    """Load a cases_pending.yaml and report which cases still have null macros."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    cases = data.get("cases") or []

    null_cases: list[str] = []
    for c in cases:
        gt = (c.get("metadata") or {}).get("ground_truth") or {}
        if any(v is None for v in gt.values()):
            null_cases.append(c.get("name", "?"))

    total = len(cases)
    null_count = len(null_cases)
    done_count = total - null_count

    print("=== Cases Pending Manual Lookup ===")
    print(f"Total: {total} | Done: {done_count} | Pending: {null_count}")
    if null_cases:
        print("\nCases still needing macro lookup:")
        for name in null_cases:
            print(f"  - {name}")
    else:
        print("\nAll cases have macro values filled in!")
