"""
Integration tests for POST /calories/process-note.

Each test makes real LLM calls via OpenRouter — run selectively:

    # One category
    pytest -m integration -k "food" -x
    pytest -m integration -k "workout" -x
    pytest -m integration -k "drink" -x

    # Single entry (paste the note text)
    pytest -m integration -k "apple"

    # Full suite (slow, ~400 LLM calls)
    pytest -m integration

Auth is bypassed via the fixture in conftest.py.
"""

import pytest

from tests.entries import COMBINED_FOODS, SINGLE_FOODS, WATER_DRINKS, WORKOUTS

pytestmark = pytest.mark.integration

_URL = "/calories/process-note"


# ── Single food items ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("text", SINGLE_FOODS, ids=SINGLE_FOODS)
def test_single_food(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    food = data["food"]
    assert food is not None
    assert food["type"] == "food", (
        f"Expected 'food' classification for: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(food["calories"], int)
    assert food["calories"] >= 0
    assert isinstance(food["protein"], (int, float))
    assert isinstance(food["fat"], (int, float))
    assert isinstance(food["carbs"], (int, float))
    assert food["source"] in ("singular", "compound", "restaurant", "inferred", "mixed")
    assert food["reasoning"]


# ── Combined / multi-item meals ────────────────────────────────────────────────


@pytest.mark.parametrize("text", COMBINED_FOODS, ids=COMBINED_FOODS)
def test_combined_food(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    food = data["food"]
    assert food is not None
    assert food["type"] == "food", (
        f"Expected 'food' classification for: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(food["calories"], int)
    assert food["calories"] > 0, f"Combined meal should have >0 calories: {text!r}"
    assert isinstance(food["protein"], (int, float))
    assert isinstance(food["fat"], (int, float))
    assert isinstance(food["carbs"], (int, float))
    assert food["source"] in ("singular", "compound", "restaurant", "inferred", "mixed")
    assert food["reasoning"]


# ── Workout entries ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("text", WORKOUTS, ids=WORKOUTS)
def test_workout(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    workout = data["workout"]
    assert workout is not None
    assert workout["type"] == "workout", (
        f"Expected 'workout' classification for: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(workout["kcal_min"], int) and workout["kcal_min"] > 0
    assert isinstance(workout["kcal_max"], int) and workout["kcal_max"] >= workout["kcal_min"]
    assert workout["method_used"] in ("hr", "volume", "met", "llm")
    assert workout["confidence"] in ("high", "medium", "low")
    assert isinstance(workout["protein_g"], int)
    assert isinstance(workout["carbs_g"], int)
    assert workout["recovery_reasoning"]
    assert isinstance(workout["clarification_needed"], bool)
    assert isinstance(workout["tools_used"], list)


@pytest.mark.parametrize("text", WORKOUTS, ids=WORKOUTS)
def test_workout_with_user_weight(client, text):
    """Same entries but with an explicit user_weight_kg — exercises tools should use it."""
    resp = client.post(_URL, json={"text": text, "user_weight_kg": 80.0})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    workout = data["workout"]
    assert workout is not None
    assert workout["type"] == "workout"
    assert workout["kcal_min"] > 0
    assert workout["kcal_max"] >= workout["kcal_min"]


# ── Water and drink entries ────────────────────────────────────────────────────


@pytest.mark.parametrize("text", WATER_DRINKS, ids=WATER_DRINKS)
def test_water_drink(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    food = data["food"]
    assert food is not None
    assert food["type"] == "food", (
        f"Expected 'food' classification for drink: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(food["calories"], int)
    assert food["calories"] >= 0
    assert isinstance(food["protein"], (int, float))
    assert isinstance(food["fat"], (int, float))
    assert isinstance(food["carbs"], (int, float))
    assert food["reasoning"]
