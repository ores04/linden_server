from types import SimpleNamespace
from datetime import datetime, timezone
from uuid import UUID

import anyio
import pytest
from fastapi.testclient import TestClient
from starlette.background import BackgroundTasks

from auth import get_current_user
from calories.models import WorkoutNutriResponse
from calories.workout.models import SessionClassification
from calories.workout.pipeline import run_workout_pipeline
from calories.workout.pipeline_models import WorkoutPipelineInputModel
from calories.workout.score_models import (
    WorkoutScoreBucketState,
    WorkoutScoreJobCreateResponse,
    WorkoutScoreJobStatusResponse,
    WorkoutScoreResult,
)
from calories.workout.checkin_extraction_agent import CheckinExtractionResult
from calories.workout.training_extraction_agent import TrainingExtractionResult
from engine.scoring.models import BucketScores
from main import app

JOB_ID = "11111111-1111-1111-1111-111111111111"
USER_ID = "22222222-2222-2222-2222-222222222222"


def _value(value, confidence=1.0, source="explicit"):
    return {
        "value": value,
        "confidence": confidence,
        "source": source,
        "inferred_from": None,
    }


def _missing():
    return _value(None, confidence=0.0, source="missing")


def _training_extraction(**overrides) -> TrainingExtractionResult:
    data = {
        "extraction_version": "1.0.0",
        "session_date_inferred": True,
        "duration_minutes": _value(45),
        "avg_hr": _value(145),
        "max_hr": _missing(),
        "distance_km": _missing(),
        "perceived_effort": _value(7, confidence=0.8),
        "exercises": [
            {
                "exercise_name": "barbell squat",
                "sets": _value(5),
                "reps": _value(5),
                "weight_kg": _value(100),
                "duration_seconds": _missing(),
                "distance_meters": _missing(),
                "rpe": _value(8),
                "soreness_mentioned": False,
                "fatigue_language": None,
                "primary_bucket": "quad_knee",
                "secondary_bucket": "posterior",
                "eccentric_coefficient": 1.3,
                "bucket_confidence": 0.9,
            }
        ],
        "ambiguity_flags": [],
    }
    data.update(overrides)
    return TrainingExtractionResult.model_validate(data)


def _checkin_extraction() -> CheckinExtractionResult:
    return CheckinExtractionResult.model_validate({
        "extraction_version": "1.0.0",
        "checkin_date_inferred": True,
        "sleep_hours": _missing(),
        "sleep_quality": _missing(),
        "mood": _missing(),
        "energy_level": _missing(),
        "subjective_fatigue": {
            "posterior": _missing(),
            "quad": _value(7, confidence=0.8, source="inferred"),
            "upper": _missing(),
            "cns": _missing(),
            "overall": _missing(),
        },
        "injury_flags": [],
        "overall_confidence": 0.8,
        "ambiguity_flags": [],
    })


def test_workout_pipeline_extracts_before_calories_and_queues_score_job(monkeypatch):
    extraction = _training_extraction()
    calls = []

    async def fake_classify(text):
        calls.append(("classify", text))
        return SessionClassification(session_type="gym", confidence="high")

    async def fake_extract(req):
        calls.append(("extract", req.note_content))
        return extraction

    async def fake_calculate(**kwargs):
        assert kwargs["extraction"] is extraction
        calls.append(("calculate", kwargs["session_type"]))
        return WorkoutNutriResponse(
            kcal_min=100,
            kcal_max=130,
            method_used="hr",
            confidence="high",
            protein_g=25,
            carbs_g=5,
            recovery_reasoning="deterministic",
            tools_used=["deterministic_hr_calories"],
        )

    async def fake_create_job(**kwargs):
        assert kwargs["training_extraction"] is extraction
        assert kwargs["user_id"] == USER_ID
        calls.append(("create_job", kwargs["session_type"]))
        return WorkoutScoreJobCreateResponse(job_id=UUID(JOB_ID))

    async def fake_process_job(job_id):
        calls.append(("process_job", job_id))

    monkeypatch.setattr("calories.workout.pipeline.classify_session", fake_classify)
    monkeypatch.setattr("calories.workout.pipeline.extract_training_data", fake_extract)
    monkeypatch.setattr("calories.workout.pipeline.calculate_workout_calories_from_training", fake_calculate)
    monkeypatch.setattr("calories.workout.pipeline.create_workout_score_job", fake_create_job)
    monkeypatch.setattr("calories.workout.pipeline.process_workout_score_job", fake_process_job)

    background_tasks = BackgroundTasks()
    output = anyio.run(
        run_workout_pipeline,
        WorkoutPipelineInputModel(workout_text="5x5 squat at 100kg", user_weight_kg=80),
        USER_ID,
        background_tasks,
    )

    assert output.score_job_id == UUID(JOB_ID)
    assert output.training_extraction is extraction
    assert output.kcal_min == 100
    assert calls[:4] == [
        ("classify", "5x5 squat at 100kg"),
        ("extract", "5x5 squat at 100kg"),
        ("calculate", "gym"),
        ("create_job", "gym"),
    ]


def test_workout_pipeline_checkin_does_not_queue_score_job(monkeypatch):
    async def fake_classify(text):
        return SessionClassification(session_type="checkin", confidence="high")

    async def fake_checkin(text):
        return _checkin_extraction()

    async def fail_create_job(**kwargs):
        raise AssertionError("check-ins should not enqueue score jobs")

    monkeypatch.setattr("calories.workout.pipeline.classify_session", fake_classify)
    monkeypatch.setattr("calories.workout.pipeline.extract_checkin_data", fake_checkin)
    monkeypatch.setattr("calories.workout.pipeline.create_workout_score_job", fail_create_job)

    output = anyio.run(
        run_workout_pipeline,
        WorkoutPipelineInputModel(workout_text="slept badly, legs sore"),
        USER_ID,
        BackgroundTasks(),
    )

    assert output.score_job_id is None
    assert output.kcal_min == 0
    assert output.checkin_extraction is not None


def test_score_job_success_writes_complete_result_only(monkeypatch):
    from calories.workout import score_service

    updates = []
    extraction = _training_extraction()

    async def fake_fetch(job_id):
        return {
            "id": job_id,
            "user_id": USER_ID,
            "status": "processing",
            "training_extraction": extraction.model_dump(),
            "user_weight_kg": 80,
            "result": None,
            "error_message": None,
        }

    async def fake_apply_delta(**kwargs):
        assert kwargs["user_id"] == USER_ID
        assert kwargs["workout_score_job_id"] == JOB_ID
        assert kwargs["bucket_load_delta"]["quad_knee"] > 0
        return SimpleNamespace(
            after_scores=BucketScores(
                posterior=10.0,
                quad_knee=25.0,
                upper_front=0.0,
                upper_back=0.0,
                cns=5.0,
            ),
            readiness_after=88.0,
            generated_at=datetime(2026, 5, 19, tzinfo=timezone.utc),
        )

    async def fake_update(job_id, payload):
        updates.append(payload)

    monkeypatch.setattr(score_service, "_fetch_job", fake_fetch)
    monkeypatch.setattr(score_service, "apply_workout_load_delta", fake_apply_delta)
    monkeypatch.setattr(score_service, "_update_job", fake_update)

    anyio.run(score_service.process_workout_score_job, JOB_ID)

    assert updates[0] == {"status": "processing", "error_message": None}
    assert updates[1]["status"] == "complete"
    assert updates[1]["result"]["readiness"] == 88.0
    assert set(updates[1]["result"]) == {
        "matched_exercises",
        "skipped_exercises",
        "bucket_load_delta",
        "bucket_load_state",
        "raw_bucket_load",
        "cns_modifier",
        "readiness",
        "confidence",
        "ambiguity_flags",
        "generated_at",
        "score_version",
    }
    assert updates[1]["result"]["score_version"] == "workout-score-v1"
    assert updates[1]["error_message"] is None


def test_score_job_failure_marks_failed_without_result(monkeypatch):
    from calories.workout import score_service

    updates = []

    async def fake_fetch(job_id):
        return {
            "id": job_id,
            "training_extraction": _training_extraction().model_dump(),
            "user_weight_kg": 80,
        }

    def fail_calculate(*, extraction, user_weight_kg):
        raise RuntimeError("no score")

    async def fake_update(job_id, payload):
        updates.append(payload)

    monkeypatch.setattr(score_service, "_fetch_job", fake_fetch)
    monkeypatch.setattr(score_service, "calculate_workout_score_delta", fail_calculate)
    monkeypatch.setattr(score_service, "_update_job", fake_update)

    anyio.run(score_service.process_workout_score_job, JOB_ID)

    assert updates[-1]["status"] == "failed"
    assert updates[-1]["result"] is None
    assert updates[-1]["error_message"] == "no score"


def test_workout_score_job_status_endpoint_enforces_ownership(monkeypatch):
    import calories.workout.score_router as score_router

    async def fake_get_job(*, job_id, user_id):
        assert job_id == JOB_ID
        assert user_id == USER_ID
        result = WorkoutScoreResult(
            matched_exercises=[],
            skipped_exercises=[],
            bucket_load_delta={
                "posterior": 0.0,
                "quad_knee": 0.0,
                "upper_front": 0.0,
                "upper_back": 0.0,
                "cns": 0.0,
            },
            bucket_load_state={
                bucket: WorkoutScoreBucketState(
                    load=0.0,
                    freshness=100.0,
                    label="fresh",
                    recovery_hours_estimate=0.0,
                )
                for bucket in ("posterior", "quad_knee", "upper_front", "upper_back", "cns")
            },
            raw_bucket_load={},
            cns_modifier=1.0,
            readiness=90.0,
            confidence=0.8,
            ambiguity_flags=[],
            generated_at=datetime(2026, 5, 19, tzinfo=timezone.utc),
        )
        return WorkoutScoreJobStatusResponse(
            job_id=UUID(JOB_ID),
            status="complete",
            result=result,
        )

    monkeypatch.setattr(score_router, "get_workout_score_job_for_user", fake_get_job)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=USER_ID)
    try:
        with TestClient(app) as client:
            response = client.get(f"/v2/calories/workout-score-jobs/{JOB_ID}")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert response.json()["result"]["readiness"] == 90.0
    assert response.json()["result"]["score_version"] == "workout-score-v1"


def test_workout_score_job_status_endpoint_returns_404_for_unowned_job(monkeypatch):
    import calories.workout.score_router as score_router

    async def fake_get_job(*, job_id, user_id):
        return None

    monkeypatch.setattr(score_router, "get_workout_score_job_for_user", fake_get_job)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=USER_ID)
    try:
        with TestClient(app) as client:
            response = client.get(f"/v2/calories/workout-score-jobs/{JOB_ID}")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 404


def test_score_result_uses_typed_frontend_shape_and_normalized_load():
    from calories.workout.score_service import calculate_workout_score

    result = calculate_workout_score(
        extraction=_training_extraction(),
        user_weight_kg=80,
    )

    assert result.score_version == "workout-score-v1"
    assert set(result.bucket_load_delta) == {"posterior", "quad_knee", "upper_front", "upper_back", "cns"}
    assert set(result.bucket_load_state) == {"posterior", "quad_knee", "upper_front", "upper_back", "cns"}
    assert result.bucket_load_state["quad_knee"].load <= 100.0
    assert result.bucket_load_state["quad_knee"].freshness >= 0.0
    assert result.matched_exercises[0].relative_intensity is not None
    assert result.matched_exercises[0].intensity_modifier is not None


def test_score_confidence_drops_when_exercises_are_skipped():
    from calories.workout.score_service import calculate_workout_score

    high_confidence = calculate_workout_score(
        extraction=_training_extraction(),
        user_weight_kg=80,
    )
    mixed = calculate_workout_score(
        extraction=_training_extraction(
            exercises=[
                _training_extraction().exercises[0].model_dump(),
                {
                    "exercise_name": "mystery movement",
                    "sets": _value(3),
                    "reps": _value(10),
                    "weight_kg": _value(20),
                    "duration_seconds": _missing(),
                    "distance_meters": _missing(),
                    "rpe": _value(8),
                    "soreness_mentioned": False,
                    "fatigue_language": None,
                    "primary_bucket": "cns",
                    "secondary_bucket": None,
                    "eccentric_coefficient": 1.0,
                    "bucket_confidence": 0.4,
                },
            ]
        ),
        user_weight_kg=80,
    )

    assert mixed.confidence < high_confidence.confidence
    assert mixed.skipped_exercises[0].exercise_name == "mystery movement"
    assert "some_exercises_unmatched_or_unscored" in mixed.ambiguity_flags
