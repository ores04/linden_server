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


def _food_item(
    item: str,
    carb_type: str = "mixed",
    fast_carb_flag: bool = False,
    intra_session_flag: bool = False,
) -> ParsedFoodItem:
    return ParsedFoodItem(
        item=item,
        carb_type=carb_type,
        fast_carb_flag=fast_carb_flag,
        intra_session_flag=intra_session_flag,
    )


def _intake(**overrides) -> IntakePipelineOutputModel:
    data = {
        "restaurant_items": [],
        "compound_items": [],
        "singular_items": [],
        "brand_items": [],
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
            recovery_carbs_g=45,
            recovery_reasoning="moderate run",
        ),
    )

    legacy = adapt_process_note_output_to_legacy_response(output)

    assert legacy.food is None
    assert legacy.water is not None
    assert legacy.water.amount_ml == 500
    assert legacy.workout is not None
    assert legacy.workout.kcal_min == 250
    assert legacy.workout.carbs_g == 45


def test_legacy_endpoint_keeps_old_response_shape(client, monkeypatch):
    async def fake_pipeline(req, *args, **kwargs):
        return _pipeline_output()

    monkeypatch.setattr("calories.service.run_process_note_pipeline", fake_pipeline)

    response = client.post("/calories/process-note", json={"text": "apple"})

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {"food", "workout", "water"}
    assert data["food"]["calories"] == 95
    assert "fast_carbs_g" not in data["food"]
    assert "alcohol_units" not in data["food"]
    assert "intake" not in data
    assert "errors" not in data


def test_v2_endpoint_returns_pipeline_response_shape(client, monkeypatch):
    async def fake_pipeline(req, *args, **kwargs):
        return _pipeline_output()

    monkeypatch.setattr("calories.process_note.router.run_process_note_pipeline", fake_pipeline)

    response = client.post("/v2/calories/process-note", json={"text": "apple"})

    assert response.status_code == 200
    data = response.json()
    assert set(data.keys()) == {"intake", "food", "water", "workout", "errors"}
    assert data["intake"]["singular_items"][0]["item"] == "apple"
    assert data["food"]["calories"] == 95
    assert data["food"]["fast_carbs_g"] == 0.0
    assert data["food"]["slow_carbs_g"] == 0.0
    assert data["food"]["mixed_carbs_g"] == 0.0
    assert data["food"]["fast_carb_flag"] is False
    assert data["food"]["intra_session_flag"] is False
    assert data["food"]["alcohol_units"] is None
    assert data["food"]["alcohol_flag"] is False
    assert data["food"]["sodium_mg"] is None
    assert data["food"]["potassium_mg"] is None
    assert data["food"]["magnesium_mg"] is None
    assert data["errors"] == []


def test_v2_endpoint_returns_recovery_carbs_g_for_workout(client, monkeypatch):
    async def fake_pipeline(req, *args, **kwargs):
        return ProcessNotePipelineOutputModel(
            intake=_intake(workout="30 min run"),
            workout=WorkoutPipelineOutputModel(
                kcal_min=250,
                kcal_max=320,
                method_used="met",
                confidence="medium",
                protein_g=20,
                recovery_carbs_g=45,
                recovery_reasoning="moderate run",
            ),
        )

    monkeypatch.setattr("calories.process_note.router.run_process_note_pipeline", fake_pipeline)

    response = client.post("/v2/calories/process-note", json={"text": "30 min run"})

    assert response.status_code == 200
    workout = response.json()["workout"]
    assert workout["recovery_carbs_g"] == 45
    assert "carbs_g" not in workout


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
    assert output.food.fast_carbs_g == 0.0
    assert output.food.slow_carbs_g == 0.0
    assert output.food.mixed_carbs_g == 0.0
    assert output.food.fast_carb_flag is False
    assert output.food.intra_session_flag is False
    assert output.food.alcohol_units is None
    assert output.food.alcohol_flag is False
    assert output.food.sodium_mg is None
    assert output.food.potassium_mg is None
    assert output.food.magnesium_mg is None


def test_food_pipeline_rolls_up_carb_flags_alcohol_and_electrolytes(monkeypatch):
    async def fake_singular_item(item, note_text=None):
        values = {
            "gel": FoodComponent(
                item="gel",
                calories=100,
                protein=0.0,
                fat=0.0,
                carbs=25.0,
                alcohol_units=None,
                sodium_mg=50.0,
                potassium_mg=20.0,
                magnesium_mg=0.0,
                reasoning="gel",
                source="singular",
            ),
            "oats": FoodComponent(
                item="oats",
                calories=150,
                protein=5.0,
                fat=3.0,
                carbs=27.0,
                alcohol_units=None,
                sodium_mg=None,
                potassium_mg=140.0,
                magnesium_mg=60.0,
                reasoning="oats",
                source="singular",
            ),
            "beer": FoodComponent(
                item="beer",
                calories=140,
                protein=1.0,
                fat=0.0,
                carbs=12.0,
                alcohol_units=1.3,
                sodium_mg=10.0,
                potassium_mg=None,
                magnesium_mg=None,
                reasoning="beer",
                source="singular",
            ),
        }
        return values[item]

    monkeypatch.setattr("calories.food.pipeline.estimate_singular_item", fake_singular_item)

    output = anyio.run(
        run_food_pipeline,
        FoodPipelineInputModel(
            singular_items=[
                _food_item("gel", carb_type="fast", fast_carb_flag=True, intra_session_flag=True),
                _food_item("oats", carb_type="slow"),
                _food_item("beer", carb_type="mixed"),
            ],
            compound_items=[],
            restaurant_items=[],
            brand_items=[],
        ),
    )

    assert output.calories == 390
    assert output.carbs == 64.0
    assert output.fast_carbs_g == 25.0
    assert output.slow_carbs_g == 27.0
    assert output.mixed_carbs_g == 12.0
    assert output.fast_carb_flag is True
    assert output.intra_session_flag is True
    assert output.alcohol_units == 1.3
    assert output.alcohol_flag is True
    assert output.sodium_mg == 60.0
    assert output.potassium_mg == 160.0
    assert output.magnesium_mg == 60.0
    assert output.components is not None
    assert output.components[0].fast_carb_flag is True
    assert output.components[2].alcohol_units == 1.3


def test_food_pipeline_keeps_optional_rollups_null_when_no_component_values(monkeypatch):
    async def fake_singular_item(item, note_text=None):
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
            singular_items=[_food_item("apple")],
            compound_items=[],
            restaurant_items=[],
            brand_items=[],
        ),
    )

    assert output.alcohol_units is None
    assert output.alcohol_flag is False
    assert output.sodium_mg is None
    assert output.potassium_mg is None
    assert output.magnesium_mg is None
    assert output.mixed_carbs_g == 20.0


def test_food_pipeline_passes_note_text_to_product_backed_estimators(monkeypatch):
    calls = []

    async def fake_singular_item(item, note_text=None):
        calls.append(("singular", item, note_text))
        return FoodComponent(
            item=item,
            calories=100,
            protein=4.0,
            fat=2.0,
            carbs=18.0,
            reasoning="singular",
            source="singular",
        )

    async def fake_compound_item(item, note_text=None):
        calls.append(("compound", item, note_text))
        return FoodComponent(
            item=item,
            calories=280,
            protein=8.0,
            fat=10.0,
            carbs=38.0,
            reasoning="compound",
            source="compound",
        )

    monkeypatch.setattr("calories.food.pipeline.estimate_singular_item", fake_singular_item)
    monkeypatch.setattr("calories.food.pipeline.estimate_compound_item", fake_compound_item)

    output = anyio.run(
        run_food_pipeline,
        FoodPipelineInputModel(
            singular_items=[_food_item("1 Banane")],
            compound_items=[_food_item("Brötchen mit Nutella")],
            restaurant_items=[],
            brand_items=[],
            note_text="Ich hatte ein Brötchen mit Nutella und 1 Banane.",
        ),
    )

    assert output.calories == 380
    assert calls == [
        ("singular", "1 Banane", "Ich hatte ein Brötchen mit Nutella und 1 Banane."),
        ("compound", "Brötchen mit Nutella", "Ich hatte ein Brötchen mit Nutella und 1 Banane."),
    ]


def test_food_pipeline_skips_failed_individual_items(monkeypatch):
    async def fake_singular_item(item, note_text=None):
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
            brand_items=[],
        ),
    )

    assert output.calories == 100
    assert output.protein == 1.0
    assert output.source == "singular"


def test_food_pipeline_routes_restaurant_items_to_restaurant_agent(monkeypatch):
    async def fail_product_item(item, note_text=None):
        raise AssertionError("product-backed estimators should not handle restaurant items")

    async def fake_restaurant_item(item, note_text=None):
        return FoodComponent(
            item=item,
            calories=540,
            protein=25.0,
            fat=28.0,
            carbs=46.0,
            reasoning="official restaurant data",
            source="restaurant",
        )

    monkeypatch.setattr("calories.food.pipeline.estimate_singular_item", fail_product_item)
    monkeypatch.setattr("calories.food.pipeline.estimate_compound_item", fail_product_item)
    monkeypatch.setattr("calories.food.pipeline.estimate_brand_item", fail_product_item)
    monkeypatch.setattr("calories.food.pipeline.estimate_restaurant_item", fake_restaurant_item)

    output = anyio.run(
        run_food_pipeline,
        FoodPipelineInputModel(
            singular_items=[],
            compound_items=[],
            restaurant_items=[_food_item("McDonald's Big Mac")],
            brand_items=[],
        ),
    )

    assert output.calories == 540
    assert output.source == "restaurant"


def test_food_pipeline_raises_when_all_items_fail(monkeypatch):
    async def fake_singular_item(item, note_text=None):
        raise RuntimeError("provider failed")

    monkeypatch.setattr("calories.food.pipeline.estimate_singular_item", fake_singular_item)

    with pytest.raises(HTTPException) as exc:
        anyio.run(
            run_food_pipeline,
            FoodPipelineInputModel(
                singular_items=[_food_item("bad item")],
                compound_items=[],
                restaurant_items=[],
                brand_items=[],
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
