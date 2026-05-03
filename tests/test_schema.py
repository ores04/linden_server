"""
Schema smoke tests — no integration mark, run in CI without LLM calls.

These verify the shape of NutriResponse for a small set of inputs.
The real LLM is called, but the focus is on response structure not correctness.
Requires OPENROUTER_API_KEY in the environment to pass; skip otherwise.
"""

import os

import pytest

_URL = "/calories/process-note"
_has_api_key = bool(os.getenv("OPENROUTER_API_KEY", "").strip("test-"))


@pytest.mark.skipif(not _has_api_key, reason="OPENROUTER_API_KEY not set")
class TestResponseShape:
    """Structural checks on the NutriResponse discriminated union."""

    FOOD_REQUIRED = {"type", "calories", "protein", "fat", "carbs", "reasoning", "source"}
    WORKOUT_REQUIRED = {
        "type", "kcal_min", "kcal_max", "method_used", "confidence",
        "protein_g", "carbs_g", "recovery_reasoning", "clarification_needed", "tools_used",
    }

    @pytest.mark.parametrize("text", ["apple", "bowl of oatmeal"])
    def test_food_response_has_required_fields(self, client, text):
        resp = client.post(_URL, json={"text": text})
        assert resp.status_code == 200
        data = resp.json()
        assert data["food"] is not None
        assert self.FOOD_REQUIRED.issubset(data["food"].keys())

    @pytest.mark.parametrize("text", ["30 min easy run", "1 hour gym session"])
    def test_workout_response_has_required_fields(self, client, text):
        resp = client.post(_URL, json={"text": text})
        assert resp.status_code == 200
        data = resp.json()
        if data["workout"] is not None:
            assert self.WORKOUT_REQUIRED.issubset(data["workout"].keys())

    def test_previous_text_triggers_infer_path(self, client):
        resp = client.post(
            _URL,
            json={
                "text": "200g chicken breast grilled",
                "previous_text": "100g chicken breast grilled",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["food"] is not None
        assert data["food"]["type"] == "food"
        assert data["food"]["calories"] > 0
        assert isinstance(data["food"]["protein"], (int, float))
        assert isinstance(data["food"]["fat"], (int, float))
        assert isinstance(data["food"]["carbs"], (int, float))

    def test_user_weight_accepted(self, client):
        resp = client.post(
            _URL,
            json={"text": "45 min zone 2 run", "user_weight_kg": 75.0},
        )
        assert resp.status_code == 200
        assert resp.json()["workout"]["type"] == "workout"

    def test_type_field_is_discriminator(self, client):
        for text in ("apple", "30 min easy run"):
            resp = client.post(_URL, json={"text": text})
            assert resp.status_code == 200
            data = resp.json()
            typed_responses = [
                value["type"]
                for value in (data["food"], data["workout"], data["water"])
                if value is not None
            ]
            assert set(typed_responses).issubset({"food", "workout", "water"})
            assert typed_responses
