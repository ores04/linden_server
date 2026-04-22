"""Runner for the German food logging eval harness.

Usage:
    uv run python -m eval.runner              # all categories
    uv run python -m eval.runner --category A # single category
    uv run python -m eval.runner -c A B       # multiple categories
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

from fastapi import HTTPException
from pydantic_evals.evaluators.llm_as_a_judge import set_default_judge_model

set_default_judge_model("openrouter:google/gemini-3-flash-preview")

from calories.models import ProcessNoteRequest
from calories.service import process_note
from eval.datasets import build_dataset, per_category_report
from eval.models import FoodLogInput, FoodLogOutput

_RESULTS_DIR = Path(__file__).parent / "results"

_SOURCE_TO_ROUTE: dict[str, Literal["infer_agent", "determine_agent", "search_agent", "clarify"]] = {
    "singular":   "determine_agent",
    "compound":   "determine_agent",
    "restaurant": "search_agent",
    "inferred":   "infer_agent",
    "mixed":      "determine_agent",
}

_SOURCE_TO_CONFIDENCE = {
    "singular":   0.9,
    "compound":   0.85,
    "restaurant": 0.8,
    "inferred":   0.85,
    "mixed":      0.8,
}


async def task(inp: FoodLogInput) -> FoodLogOutput:
    req = ProcessNoteRequest(text=inp.text, previous_text=inp.previous_text)
    try:
        result = await process_note(req)
    except HTTPException as exc:
        raise RuntimeError(f"Pipeline error {exc.status_code}: {exc.detail}") from exc

    if result.food is None:
        raise RuntimeError("Pipeline returned no food response")

    food = result.food
    return FoodLogOutput(
        kcal=float(food.calories),
        carbs_g=food.carbs,
        fat_g=food.fat,
        protein_g=food.protein,
        route_used=_SOURCE_TO_ROUTE.get(food.source, "determine_agent"),
        portion_assumptions={},
        confidence=_SOURCE_TO_CONFIDENCE.get(food.source, 0.75),
    )


async def main(categories: list[str] | None = None) -> None:
    dataset = build_dataset(categories=categories)

    if not dataset.cases:
        print(f"No cases found for categories: {categories}")
        return

    label = f"categories={categories}" if categories else "all categories"
    print(f"Running eval on {len(dataset.cases)} cases ({label})")

    report = await dataset.evaluate(task, max_concurrency=4)

    print("\n=== Evaluation Report ===")
    report.print()

    results: list[dict] = []
    for case_report in report.cases:
        row: dict = {"name": case_report.name}
        matched = next((c for c in dataset.cases if c.name == case_report.name), None)
        if matched is not None:
            meta = matched.metadata
            if meta is not None:
                row["category"] = meta.category  # type: ignore[union-attr]
        for score_name, score in case_report.scores.items():
            row[score_name] = score.value
        results.append(row)

    per_category_report(results)

    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = _RESULTS_DIR / "latest.json"
    output_path.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the food logging eval harness")
    parser.add_argument(
        "-c", "--category",
        nargs="+",
        metavar="CAT",
        help="One or more category letters to run (e.g. -c A B). Omit to run all.",
    )
    args = parser.parse_args()
    asyncio.run(main(categories=args.category))