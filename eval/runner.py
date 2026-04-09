"""Runner for the German food logging eval harness.

Usage:
    uv run python -m eval.runner

Wire in the real pipeline by replacing the import of `run_food_pipeline` below.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from pydantic_evals.evaluators.llm_as_a_judge import set_default_judge_model

set_default_judge_model("openrouter:google/gemini-3-flash-preview")

from eval.datasets import build_dataset, per_category_report
from eval.models import FoodLogInput, FoodLogOutput
from eval.pipeline_stub import run_food_pipeline  # swap for real pipeline

_RESULTS_DIR = Path(__file__).parent / "results"


async def task(inp: FoodLogInput) -> FoodLogOutput:
    return await run_food_pipeline(inp)


async def main() -> None:
    dataset = build_dataset()
    report = await dataset.evaluate(task, max_concurrency=4)

    print("\n=== Evaluation Report ===")
    report.print()

    # Build a flat list of per-case score dicts for the category breakdown
    results: list[dict] = []
    for case_report in report.cases:
        row: dict = {"name": case_report.name}
        # Pull category from the matched dataset case metadata
        matched = next((c for c in dataset.cases if c.name == case_report.name), None)
        if matched and matched.metadata:
            row["category"] = matched.metadata.category
        for score_name, score in case_report.scores.items():
            row[score_name] = score.value
        results.append(row)

    per_category_report(results)

    # Save full report to JSON
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = _RESULTS_DIR / "latest.json"
    output_path.write_text(
        json.dumps(
            [r for r in results],
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
