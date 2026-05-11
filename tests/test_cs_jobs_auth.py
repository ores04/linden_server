from types import SimpleNamespace
from uuid import UUID

import anyio
from fastapi.testclient import TestClient

from cs.auth import get_cs_user
from cs.jobs.models import JobCreateResponse
from main import app


JOB_ID = "11111111-1111-1111-1111-111111111111"
PROJECT_ID = "22222222-2222-2222-2222-222222222222"


def _fake_cs_user():
    return SimpleNamespace(id="user-123")


def _image_file():
    return {"images": ("screen.png", b"png-bytes", "image/png")}


def test_get_job_status_for_user_hides_jobs_from_other_projects(monkeypatch):
    import cs.jobs.service as job_service

    async def fake_fetch_job(job_id):
        assert job_id == JOB_ID
        return {
            "id": JOB_ID,
            "project_id": PROJECT_ID,
            "status": "pending",
            "screen_count": 1,
            "processed_count": 0,
            "error_message": None,
        }

    async def fake_get_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return None

    monkeypatch.setattr(job_service, "_fetch_job", fake_fetch_job)
    monkeypatch.setattr(job_service, "get_project", fake_get_project)

    response = anyio.run(job_service.get_job_status_for_user, JOB_ID, "user-123")

    assert response is None


def test_get_job_status_for_user_returns_owned_job(monkeypatch):
    import cs.jobs.service as job_service

    async def fake_fetch_job(job_id):
        return {
            "id": JOB_ID,
            "project_id": PROJECT_ID,
            "status": "complete",
            "screen_count": 2,
            "processed_count": 2,
            "error_message": None,
        }

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id, owner_id=user_id)

    monkeypatch.setattr(job_service, "_fetch_job", fake_fetch_job)
    monkeypatch.setattr(job_service, "get_project", fake_get_project)

    response = anyio.run(job_service.get_job_status_for_user, JOB_ID, "user-123")

    assert response is not None
    assert str(response.job_id) == JOB_ID
    assert response.status == "complete"
    assert response.screen_count == 2


def test_create_cs_job_requires_project_ownership(monkeypatch):
    import cs.jobs.router as jobs_router

    async def fake_get_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return None

    async def fail_create_job(*args, **kwargs):
        raise AssertionError("create_job should not run for an unowned project.")

    monkeypatch.setattr(jobs_router, "get_project", fake_get_project)
    monkeypatch.setattr(jobs_router, "create_job", fail_create_job)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.post(
                "/cs/jobs",
                data={"app_name": "Demo", "project_id": PROJECT_ID},
                files=_image_file(),
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."


def test_create_cs_job_allows_owned_project(monkeypatch):
    import cs.jobs.router as jobs_router

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id, owner_id=user_id)

    async def fake_create_job(app_name, image_data_list, project_id):
        assert app_name == "Demo"
        assert project_id == PROJECT_ID
        assert len(image_data_list) == 1
        return JobCreateResponse(job_id=UUID(JOB_ID))

    async def fake_process_screens(*args, **kwargs):
        return None

    monkeypatch.setattr(jobs_router, "get_project", fake_get_project)
    monkeypatch.setattr(jobs_router, "create_job", fake_create_job)
    monkeypatch.setattr(jobs_router, "process_screens", fake_process_screens)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.post(
                "/cs/jobs",
                data={"app_name": "Demo", "project_id": PROJECT_ID},
                files=_image_file(),
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 202, response.text
    assert response.json() == {"job_id": JOB_ID, "status": "pending"}


def test_read_cs_job_hides_unowned_job(monkeypatch):
    import cs.jobs.router as jobs_router

    async def fake_get_job_status_for_user(job_id, user_id):
        assert job_id == JOB_ID
        assert user_id == "user-123"
        return None

    monkeypatch.setattr(jobs_router, "get_job_status_for_user", fake_get_job_status_for_user)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.get(f"/cs/jobs/{JOB_ID}")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 404
    assert response.json()["detail"] == "Job not found."


def test_read_cs_job_graph_hides_unowned_job(monkeypatch):
    import cs.graph.router as graph_router

    async def fake_get_job_status_for_user(job_id, user_id):
        assert job_id == JOB_ID
        assert user_id == "user-123"
        return None

    async def fail_get_graph(*args, **kwargs):
        raise AssertionError("get_graph should not run for an unowned job.")

    monkeypatch.setattr(graph_router, "get_job_status_for_user", fake_get_job_status_for_user)
    monkeypatch.setattr(graph_router, "get_graph", fail_get_graph)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.get(f"/cs/jobs/{JOB_ID}/graph")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 404
    assert response.json()["detail"] == "Job not found."
