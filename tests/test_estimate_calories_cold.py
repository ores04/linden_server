def test_estimate_calories_cold_without_session(client):
    payload = {
        "profile": {
            "sex": "male",
            "age": 31,
            "height_cm": 182,
            "weight_kg": 79,
            "body_fat_pct": None,
            "sport": "running",
            "training_level": "amateur",
            "resting_hr": None,
            "vo2max": None,
        },
        "session": None,
    }

    resp = client.post("/estimate-calories-cold", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["bmr_formula"] == "mifflin-st-jeor"
    assert data["estimated_activity_kcal"] is None
    assert data["confidence"] == "low"
    assert data["session"] is None
    assert isinstance(data["notes"], list) and len(data["notes"]) >= 1


def test_estimate_calories_cold_strength_session(client):
    payload = {
        "profile": {
            "sex": "female",
            "age": 27,
            "height_cm": 170,
            "weight_kg": 63,
            "body_fat_pct": 22,
            "sport": "strength",
            "training_level": "competitive",
            "resting_hr": 58,
            "vo2max": 46.5,
        },
        "session": {
            "type": "strength",
            "total_duration_min": 48,
            "exercises": [
                {"sets": 4, "reps": 6, "weight_kg": 80},
                {"sets": 3, "reps": 10, "weight_kg": 50, "rep_duration_s": 2.8},
            ],
            "cardio": None,
        },
    }

    resp = client.post("/estimate-calories-cold", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["bmr_formula"] == "katch-mccardle"
    assert data["estimated_activity_kcal"] is not None
    assert data["session"] is not None
    assert data["session"]["type"] == "strength"
    assert data["session"]["epoc_kcal"] is not None


def test_estimate_calories_cold_cardio_karvonen(client):
    payload = {
        "profile": {
            "sex": "male",
            "age": 35,
            "height_cm": 178,
            "weight_kg": 82,
            "body_fat_pct": 15,
            "sport": "cycling",
            "training_level": "recreational",
            "resting_hr": 52,
            "vo2max": 50,
        },
        "session": {
            "type": "cardio",
            "total_duration_min": 60,
            "exercises": None,
            "cardio": {
                "avg_hr": 145,
                "distance_km": None,
            },
        },
    }

    resp = client.post("/estimate-calories-cold", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["session"] is not None
    assert data["session"]["method_used"] == "karvonen"
    assert data["estimated_activity_kcal"] is not None


def test_estimate_calories_cold_missing_required_field_returns_422(client):
    resp = client.post("/estimate-calories-cold", json={})
    assert resp.status_code == 422
    detail = resp.json().get("detail", [])
    assert any(item.get("loc") == ["body", "profile"] for item in detail)

