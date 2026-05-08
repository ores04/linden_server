from __future__ import annotations

import pytest

from calories.food.models import FoodPipelineOutputModel
from calories.intake.models import IntakePipelineOutputModel
from calories.models import ParsedFoodItem
from calories.process_note.models import ProcessNotePipelineOutputModel
from calories.water.models import WaterPipelineOutputModel
from calories.workout.pipeline_models import WorkoutPipelineOutputModel
from eval.agent_datasets import build_agent_dataset
from eval.agent_models import AgentEvalInput
from eval.agent_runner import task


def test_agent_dataset_loads_25_cases():
    dataset = build_agent_dataset()

    assert len(dataset.cases) == 25


def test_agent_dataset_has_five_cases_per_stage():
    stages = ["intake", "food", "water", "workout", "process_note_v2"]

    for stage in stages:
        dataset = build_agent_dataset(stage=stage)
        assert len(dataset.cases) == 5
        assert all(case.inputs.stage == stage for case in dataset.cases)


@pytest.mark.anyio
async def test_agent_runner_dispatches_each_stage(monkeypatch):
    async def fake_intake(req):
        return IntakePipelineOutputModel(
            restaurant_items=[],
            compound_items=[],
            singular_items=[
                ParsedFoodItem(
                    item="banana",
                    carb_type="fast",
                    fast_carb_flag=True,
                    intra_session_flag=False,
                )
            ],
            brand_items=[],
            water=[],
            workout=None,
            edit_delta=None,
        )

    async def fake_food(req):
        return FoodPipelineOutputModel(
            calories=100,
            protein=1.0,
            fat=0.0,
            carbs=25.0,
            fast_carbs_g=25.0,
            fast_carb_flag=True,
            reasoning="mock",
            source="singular",
        )

    async def fake_water(req):
        return WaterPipelineOutputModel(
            amount_ml=500,
            reasoning="mock",
            source="direct",
        )

    async def fake_workout(req):
        return WorkoutPipelineOutputModel(
            kcal_min=100,
            kcal_max=120,
            method_used="met",
            confidence="low",
            protein_g=10,
            recovery_carbs_g=15,
            recovery_reasoning="mock",
        )

    async def fake_process_note(req):
        return ProcessNotePipelineOutputModel(
            intake=await fake_intake(req),
            food=await fake_food(req),
            errors=[],
        )

    monkeypatch.setattr("eval.agent_runner.run_intake_pipeline", fake_intake)
    monkeypatch.setattr("eval.agent_runner.run_food_pipeline", fake_food)
    monkeypatch.setattr("eval.agent_runner.run_water_pipeline", fake_water)
    monkeypatch.setattr("eval.agent_runner.run_workout_pipeline", fake_workout)
    monkeypatch.setattr("eval.agent_runner.run_process_note_pipeline", fake_process_note)

    intake = await task(AgentEvalInput(stage="intake", payload={"text": "banana"}))
    food = await task(
        AgentEvalInput(
            stage="food",
            payload={
                "singular_items": [
                    {
                        "item": "banana",
                        "carb_type": "fast",
                        "fast_carb_flag": True,
                        "intra_session_flag": False,
                    }
                ],
                "compound_items": [],
                "restaurant_items": [],
                "brand_items": [],
            },
        )
    )
    water = await task(AgentEvalInput(stage="water", payload={"water_items": ["500ml water"]}))
    workout = await task(
        AgentEvalInput(stage="workout", payload={"workout_text": "30 min easy run"})
    )
    process_note = await task(
        AgentEvalInput(stage="process_note_v2", payload={"text": "banana"})
    )

    assert intake.output["intake"]["singular_items"][0]["item"] == "banana"
    assert food.output["food"]["fast_carbs_g"] == 25.0
    assert water.output["water"]["amount_ml"] == 500
    assert workout.output["workout"]["recovery_carbs_g"] == 15
    assert process_note.output["food"]["calories"] == 100
