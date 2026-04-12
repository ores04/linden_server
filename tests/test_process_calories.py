def test_process_calories_without_optional_fields(client):
    payload = {
        "profile": {
            "sex": "male",
            "age": 30,
            "height_cm": 180,
            "weight_kg": 80,
            "body_fat_pct": None,
        },
        "day": {
            "calories_in": 2500,
            "water_ml": 2200,
            "weight_kg": 80.1,
        },
        "previous_day": None,
        "session": None,
    }

    resp = client.post("/process-calories", json=payload)
    assert resp.status_code == 200, resp.text

    data = resp.json()
    assert data["bmr_formula"] == "mifflin-st-jeor"
    assert data["session"] is None
    assert data["implied_balance"] is None
    assert isinstance(data["estimated_activity_kcal"], float)


def test_process_calories_with_previous_day_and_session(client):
    payload = {
        "profile": {
            "sex": "female",
            "age": 28,
            "height_cm": 168,
            "weight_kg": 62,
            "body_fat_pct": 24,
        },
        "day": {
            "calories_in": 2200,
            "water_ml": 2400,
            "weight_kg": 62.4,
        },
        "previous_day": {
            "calories_in": 2100,
            "water_ml": 1800,
            "weight_kg": 62.0,
        },
        "session": {
            "total_duration_min": 50,
            "exercises": [
                {"sets": 4, "reps": 8, "weight_kg": 70},
                {"sets": 3, "reps": 10, "weight_kg": 40, "rep_duration_s": 2.5},
            ],
        },
    }

    resp = client.post("/process-calories", json=payload)
    assert resp.status_code == 200, resp.text

    data = resp.json()
    assert data["bmr_formula"] == "katch-mccArdle"
    assert isinstance(data["implied_balance"], float)
    assert data["session"] is not None
    assert data["estimated_activity_kcal"] == data["session"]["kcal_total"]


def test_process_calories_missing_required_field_returns_422(client):
    resp = client.post("/process-calories", json={})
    assert resp.status_code == 422

    detail = resp.json().get("detail", [])
    assert detail
    assert any(item.get("loc") == ["body", "profile"] for item in detail)

