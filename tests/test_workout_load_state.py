from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import anyio
import pytest
from fastapi.testclient import TestClient

from auth import get_current_user
from calories.workout.load_state_models import (
    WorkoutLoadStateResponse,
    WorkoutScoreEventSummary,
    WorkoutScoreEventsResponse,
)
from calories.workout.score_models import WorkoutScoreBucketState
from engine.scoring.models import BucketScores
from main import app

USER_ID = "22222222-2222-2222-2222-222222222222"
JOB_ID = "11111111-1111-1111-1111-111111111111"


def test_apply_workout_load_delta_creates_state_and_event(monkeypatch):
    from calories.workout import load_state_service

    saved = []
    events = []
    now = datetime(2026, 5, 19, 12, tzinfo=timezone.utc)

    async def fake_fetch(user_id):
        return None

    async def fake_save(**kwargs):
        saved.append(kwargs)

    async def fake_insert(**kwargs):
        events.append(kwargs)

    monkeypatch.setattr(load_state_service, "_fetch_load_state_row", fake_fetch)
    monkeypatch.setattr(load_state_service, "_save_load_state_row", fake_save)
    monkeypatch.setattr(load_state_service, "_insert_score_event", fake_insert)

    mutation = anyio.run(
        lambda: load_state_service.apply_workout_load_delta(
            user_id=USER_ID,
            workout_score_job_id=JOB_ID,
            bucket_load_delta={
                "posterior": 10.0,
                "quad_knee": 20.0,
                "upper_front": 0.0,
                "upper_back": 0.0,
                "cns": 5.0,
            },
            confidence=0.82,
            cns_modifier=1.1,
            generated_at=now,
        )
    )

    assert mutation.before_scores.posterior == pytest.approx(0.0)
    assert mutation.after_scores.posterior == pytest.approx(10.0)
    assert mutation.readiness_after == pytest.approx(93.0)
    assert saved[0]["user_id"] == USER_ID
    assert saved[0]["scores"].quad_knee == pytest.approx(20.0)
    assert events[0]["workout_score_job_id"] == JOB_ID
    assert events[0]["bucket_load_delta"]["cns"] == pytest.approx(5.0)


def test_apply_workout_load_delta_decays_existing_state_before_adding(monkeypatch):
    from calories.workout import load_state_service

    saved = []
    now = datetime(2026, 5, 19, 12, tzinfo=timezone.utc)
    previous = now - timedelta(hours=24)

    async def fake_fetch(user_id):
        return {
            "user_id": user_id,
            "posterior": 50.0,
            "quad_knee": 0.0,
            "upper_front": 0.0,
            "upper_back": 0.0,
            "cns": 0.0,
            "confidence": 0.7,
            "last_updated_at": previous.isoformat(),
            "score_version": "workout-score-v1",
        }

    async def fake_save(**kwargs):
        saved.append(kwargs)

    async def fake_insert(**kwargs):
        pass

    monkeypatch.setattr(load_state_service, "_fetch_load_state_row", fake_fetch)
    monkeypatch.setattr(load_state_service, "_save_load_state_row", fake_save)
    monkeypatch.setattr(load_state_service, "_insert_score_event", fake_insert)

    mutation = anyio.run(
        lambda: load_state_service.apply_workout_load_delta(
            user_id=USER_ID,
            workout_score_job_id=JOB_ID,
            bucket_load_delta={
                "posterior": 10.0,
                "quad_knee": 0.0,
                "upper_front": 0.0,
                "upper_back": 0.0,
                "cns": 0.0,
            },
            confidence=0.8,
            cns_modifier=1.0,
            generated_at=now,
        )
    )

    assert mutation.before_scores.posterior == pytest.approx(32.5, abs=0.01)
    assert mutation.after_scores.posterior == pytest.approx(42.5, abs=0.01)
    assert saved[0]["scores"].posterior == pytest.approx(42.5, abs=0.01)


def test_workout_load_state_endpoint_uses_authenticated_user(monkeypatch):
    import calories.workout.load_state_router as load_state_router

    async def fake_state(*, user_id):
        assert user_id == USER_ID
        return WorkoutLoadStateResponse(
            bucket_load_state={
                bucket: WorkoutScoreBucketState(
                    load=0.0,
                    freshness=100.0,
                    label="fresh",
                    recovery_hours_estimate=0.0,
                )
                for bucket in ("posterior", "quad_knee", "upper_front", "upper_back", "cns")
            },
            readiness=100.0,
            confidence=0.0,
            last_updated_at=datetime(2026, 5, 19, tzinfo=timezone.utc),
        )

    monkeypatch.setattr(load_state_router, "get_workout_load_state_for_user", fake_state)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=USER_ID)
    try:
        with TestClient(app) as client:
            response = client.get("/v2/calories/workout-load-state")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert response.json()["readiness"] == 100.0
    assert response.json()["bucket_load_state"]["posterior"]["label"] == "fresh"


def test_workout_score_events_endpoint_uses_authenticated_user(monkeypatch):
    import calories.workout.load_state_router as load_state_router

    async def fake_events(*, user_id, limit):
        assert user_id == USER_ID
        assert limit == 5
        return WorkoutScoreEventsResponse(
            events=[
                WorkoutScoreEventSummary(
                    id="33333333-3333-3333-3333-333333333333",
                    workout_score_job_id=JOB_ID,
                    created_at=datetime(2026, 5, 19, tzinfo=timezone.utc),
                    readiness_before=78.0,
                    readiness_after=67.2,
                    bucket_load_delta={"quad_knee": 25.0},
                )
            ]
        )

    monkeypatch.setattr(load_state_router, "list_workout_score_events_for_user", fake_events)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=USER_ID)
    try:
        with TestClient(app) as client:
            response = client.get("/v2/calories/workout-score-events?limit=5")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert response.json()["events"][0]["workout_score_job_id"] == JOB_ID
    assert response.json()["events"][0]["bucket_load_delta"]["quad_knee"] == 25.0


def test_bucket_state_labels_are_frontend_safe():
    from calories.workout.load_state_service import bucket_state_from_scores

    state = bucket_state_from_scores(
        BucketScores(
            posterior=10.0,
            quad_knee=35.0,
            upper_front=60.0,
            upper_back=85.0,
            cns=0.0,
        )
    )

    assert state["posterior"].label == "fresh"
    assert state["quad_knee"].label == "moderate"
    assert state["upper_front"].label == "loaded"
    assert state["upper_back"].label == "fatigued"
