from types import SimpleNamespace

import anyio
import pytest
from fastapi import HTTPException

from calories.food.models import FoodPipelineInputModel, FoodPipelineOutputModel
from calories.food.pipeline import run_food_pipeline
from calories.intake.models import IntakePipelineOutputModel
from calories.models import FoodComponent, ParsedFoodItem
from calories.process_note.adapters import adapt_process_note_output_to_legacy_response
from calories.process_note.models import ProcessNotePipelineInputModel, ProcessNotePipelineOutputModel
from calories.process_note.service import run_process_note_pipeline
from calories.water.models import WaterPipelineOutputModel
from calories.workout.pipeline_models import WorkoutPipelineOutputModel


def _food_item(item: str) -> ParsedFoodItem:
    return ParsedFoodItem(
        item=item,
        carb_type="mixed",
        fast_carb_flag=False,
        intra_session_flag=False,
    )


def _intake(**overrides) -> IntakePipelineOutputModel:
    data = {
        "restaurant_items": [],
        "compound_items": [],
        "singular_items": [],
        "water": [],
        "workout": None,
        "edit_delta": None,
    }
    data.update(overrides)
    return IntakePipelineOutputModel(**data)


def _pipeline_output() -> ProcessNotePipelineOutputModel:
    return ProcessNotePipelineOutputModel(
        intake=_intake(singular_items=[_food_item("apple")]),
        food=FoodPipelineOutputModel(
            calories=95,
            protein=0.5,
            fat=0.3,
            carbs=25.0,
            reasoning="apple estimate",
            source="singular",
        ),
    )


def test_legacy_adapter_maps_v2_food_to_composed_response():
    legacy = adapt_process_note_output_to_legacy_response(_pipeline_output())

    assert legacy.food is not None
    assert legacy.food.type == "food"
    assert legacy.food.calories == 95
    assert legacy.food.source == "singular"
    assert legacy.water is None
    assert legacy.workout is None


def test_legacy_adapter_maps_mixed_v2_outputs_to_composed_response():
    output = ProcessNotePipelineOutputModel(
        intake=_intake(water=["500ml water"], workout="30 min run"),
        water=WaterPipelineOutputModel(
            amount_ml=500,
            reasoning="explicit amount",
            source="direct",
        ),
        workout=WorkoutPipelineOutputModel(
            kcal_min=250,
            kcal_max=320,
            method_used="met",
            confidence="medium",
            protein_g=20,
            carbs_g=45,
            recovery_reasoning="moderate run",
        ),
    )

    legacy = adapt_process_note_output_to_legacy_response(output)

    assert legacy.food is None
    assert legacy.water is not None
    assert legacy.water.amount_ml == 500
    assert legacy.workout is not None
    assert legacy.workout.kcal_min == 250


def test_legacy_endpoint_keeps_old_response_shape(client, monkeypatch):
    async def fake_pipeline(req):
        return _pipeline_output()

    monkeypatch.setattr("calories.service.run_process_note_pipeline", fake_pipeline)

    response = client.post("/calories/process-note", json={"text": "apple"})

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {"food", "workout", "water"}
    assert data["food"]["calories"] == 95
    assert "intake" not in data
    assert "errors" not in data


def test_v2_endpoint_returns_pipeline_response_shape(client, monkeypatch):
    async def fake_pipeline(req):
        return _pipeline_output()

    monkeypatch.setattr("calories.process_note.router.run_process_note_pipeline", fake_pipeline)

    response = client.post("/v2/calories/process-note", json={"text": "apple"})

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {"intake", "food", "water", "workout", "errors"}
    assert data["intake"]["singular_items"][0]["item"] == "apple"
    assert data["food"]["calories"] == 95
    assert data["errors"] == []


def test_edit_delta_inference_bypasses_food_pipeline(monkeypatch):
    async def fake_intake(req):
        return _intake(edit_delta="doubled", singular_items=[_food_item("apple")])

    async def fake_infer(previous_text, new_text):
        return SimpleNamespace(
            can_infer=True,
            calories=200,
            protein=2.0,
            fat=1.0,
            carbs=40.0,
            reasoning="quantity doubled",
        )

    async def fail_food_pipeline(req):
        raise AssertionError("food pipeline should not run")

    monkeypatch.setattr("calories.process_note.service.run_intake_pipeline", fake_intake)
    monkeypatch.setattr("calories.process_note.service.infer_food_note", fake_infer)
    monkeypatch.setattr("calories.process_note.service.run_food_pipeline", fail_food_pipeline)

    output = anyio.run(
        run_process_note_pipeline,
        ProcessNotePipelineInputModel(
            text="200g apple",
            previous_text="100g apple",
        ),
    )

    assert output.food is not None
    assert output.food.source == "inferred"
    assert output.food.calories == 200


def test_food_pipeline_skips_failed_individual_items(monkeypatch):
    async def fake_singular_item(item):
        if item == "bad item":
            raise RuntimeError("provider failed")
        return FoodComponent(
            item=item,
            calories=100,
            protein=1.0,
            fat=2.0,
            carbs=20.0,
            reasoning="ok",
            source="singular",
        )

    monkeypatch.setattr("calories.food.pipeline.estimate_singular_item", fake_singular_item)

    output = anyio.run(
        run_food_pipeline,
        FoodPipelineInputModel(
            singular_items=[_food_item("apple"), _food_item("bad item")],
            compound_items=[],
            restaurant_items=[],
        ),
    )

    assert output.calories == 100
    assert output.protein == 1.0
    assert output.source == "singular"


def test_food_pipeline_raises_when_all_items_fail(monkeypatch):
    async def fake_singular_item(item):
        raise RuntimeError("provider failed")

    monkeypatch.setattr("calories.food.pipeline.estimate_singular_item", fake_singular_item)

    with pytest.raises(HTTPException) as exc:
        anyio.run(
            run_food_pipeline,
            FoodPipelineInputModel(
                singular_items=[_food_item("bad item")],
                compound_items=[],
                restaurant_items=[],
            ),
        )

    assert exc.value.status_code == 502
    assert exc.value.detail == "All food item agents failed"


def test_empty_intake_output_returns_422(monkeypatch):
    async def fake_intake(req):
        return _intake()

    monkeypatch.setattr("calories.process_note.service.run_intake_pipeline", fake_intake)

    with pytest.raises(HTTPException) as exc:
        anyio.run(
            run_process_note_pipeline,
            ProcessNotePipelineInputModel(text="nothing useful"),
        )

    assert exc.value.status_code == 422
