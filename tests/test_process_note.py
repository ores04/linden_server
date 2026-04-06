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
    assert data["type"] == "food", (
        f"Expected 'food' classification for: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(data["calories"], int)
    assert data["calories"] >= 0
    assert isinstance(data["protein"], (int, float))
    assert isinstance(data["fat"], (int, float))
    assert isinstance(data["carbs"], (int, float))
    assert data["source"] in ("direct", "inferred", "search")
    assert data["reasoning"]


# ── Combined / multi-item meals ────────────────────────────────────────────────


@pytest.mark.parametrize("text", COMBINED_FOODS, ids=COMBINED_FOODS)
def test_combined_food(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    assert data["type"] == "food", (
        f"Expected 'food' classification for: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(data["calories"], int)
    assert data["calories"] > 0, f"Combined meal should have >0 calories: {text!r}"
    assert isinstance(data["protein"], (int, float))
    assert isinstance(data["fat"], (int, float))
    assert isinstance(data["carbs"], (int, float))
    assert data["source"] in ("direct", "inferred", "search")
    assert data["reasoning"]


# ── Workout entries ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("text", WORKOUTS, ids=WORKOUTS)
def test_workout(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    assert data["type"] == "workout", (
        f"Expected 'workout' classification for: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(data["calories_burned"], int)
    assert data["calories_burned"] > 0
    assert data["source"] in ("calculated", "estimated")
    assert data["exercise_type"]
    assert data["reasoning"]
    # tools_used may be empty if the agent estimated without calling a tool
    assert isinstance(data["tools_used"], list)


@pytest.mark.parametrize("text", WORKOUTS, ids=WORKOUTS)
def test_workout_with_user_weight(client, text):
    """Same entries but with an explicit user_weight_kg — exercises tools should use it."""
    resp = client.post(_URL, json={"text": text, "user_weight_kg": 80.0})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    assert data["type"] == "workout"
    assert data["calories_burned"] > 0


# ── Water and drink entries ────────────────────────────────────────────────────


@pytest.mark.parametrize("text", WATER_DRINKS, ids=WATER_DRINKS)
def test_water_drink(client, text):
    resp = client.post(_URL, json={"text": text})
    assert resp.status_code == 200, resp.text

    data = resp.json()
    assert data["type"] == "food", (
        f"Expected 'food' classification for drink: {text!r}\n"
        f"Got: {data}"
    )
    assert isinstance(data["calories"], int)
    assert data["calories"] >= 0
    assert isinstance(data["protein"], (int, float))
    assert isinstance(data["fat"], (int, float))
    assert isinstance(data["carbs"], (int, float))
    assert data["reasoning"]

