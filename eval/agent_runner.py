"""Runner for live pydantic-evals coverage of the v2 process-note agent flow.

Usage:
    uv run python -m eval.agent_runner
    uv run python -m eval.agent_runner --stage food
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import HTTPException
from pydantic import BaseModel

load_dotenv()

from calories.food.models import FoodPipelineInputModel
from calories.food.pipeline import run_food_pipeline
from calories.intake.models import IntakePipelineInputModel
from calories.intake.pipeline import run_intake_pipeline
from calories.process_note.models import ProcessNotePipelineInputModel
from calories.process_note.service import run_process_note_pipeline
from calories.water.models import WaterPipelineInputModel
from calories.water.pipeline import run_water_pipeline
from calories.workout.pipeline import run_workout_pipeline
from calories.workout.pipeline_models import WorkoutPipelineInputModel
from eval.agent_datasets import build_agent_dataset
from eval.agent_models import AgentEvalInput, AgentEvalOutput, AgentEvalStage

_RESULTS_DIR = Path(__file__).parent / "results"


def _dump(value: Any) -> dict[str, Any]:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return value
    raise TypeError(f"Cannot serialize output of type {type(value).__name__}")


async def task(inp: AgentEvalInput) -> AgentEvalOutput:
    try:
        if inp.stage == "intake":
            result = await run_intake_pipeline(IntakePipelineInputModel.model_validate(inp.payload))
            output = {"intake": _dump(result)}
        elif inp.stage == "food":
            result = await run_food_pipeline(FoodPipelineInputModel.model_validate(inp.payload))
            output = {"food": _dump(result)}
        elif inp.stage == "water":
            result = await run_water_pipeline(WaterPipelineInputModel.model_validate(inp.payload))
            output = {"water": _dump(result)}
        elif inp.stage == "workout":
            result = await run_workout_pipeline(WorkoutPipelineInputModel.model_validate(inp.payload))
            output = {"workout": _dump(result)}
        elif inp.stage == "process_note_v2":
            result = await run_process_note_pipeline(
                ProcessNotePipelineInputModel.model_validate(inp.payload)
            )
            output = _dump(result)
        else:
            raise ValueError(f"Unknown agent eval stage: {inp.stage}")
    except HTTPException as exc:
        raise RuntimeError(f"{inp.stage} pipeline error {exc.status_code}: {exc.detail}") from exc

    return AgentEvalOutput(stage=inp.stage, output=output)


async def main(stage: AgentEvalStage | None = None) -> None:
    dataset = build_agent_dataset(stage=stage)
    if not dataset.cases:
        print(f"No agent eval cases found for stage={stage!r}")
        return

    label = f"stage={stage}" if stage else "all stages"
    print(f"Running agent eval on {len(dataset.cases)} cases ({label})")
    report = await dataset.evaluate(task, max_concurrency=3)

    print("\n=== Agent Evaluation Report ===")
    report.print()

    results: list[dict[str, Any]] = []
    for case_report in report.cases:
        row: dict[str, Any] = {"name": case_report.name}
        matched = next((case for case in dataset.cases if case.name == case_report.name), None)
        if matched is not None:
            row["stage"] = matched.inputs.stage
            if matched.metadata is not None:
                row["tests"] = matched.metadata.tests
        for score_name, score in case_report.scores.items():
            row[score_name] = score.value
            reason = getattr(score, "reason", None)
            if reason:
                row[f"{score_name}_reason"] = reason
        results.append(row)

    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = _RESULTS_DIR / "agent_latest.json"
    output_path.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run v2 process-note agent evals")
    parser.add_argument(
        "--stage",
        choices=["intake", "food", "water", "workout", "process_note_v2"],
        help="Run only one stage. Omit to run all stages.",
    )
    args = parser.parse_args()
    asyncio.run(main(stage=args.stage))
