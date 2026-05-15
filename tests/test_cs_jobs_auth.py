from types import SimpleNamespace
from uuid import UUID

import anyio
from fastapi.testclient import TestClient

from cs.auth import get_cs_user
from cs.graph.models import EdgeResponse, JobGraphResponse, NavigationEdge, ScreenNode
from cs.jobs.models import JobCreateResponse
from main import app


JOB_ID = "11111111-1111-1111-1111-111111111111"
PROJECT_ID = "22222222-2222-2222-2222-222222222222"
EDGE_ID = "33333333-3333-3333-3333-333333333333"
SCREEN_ID = "44444444-4444-4444-4444-444444444444"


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


def test_delete_cs_project_requires_bearer_token(monkeypatch):
    import cs.projects.router as projects_router

    async def fail_delete_project(*args, **kwargs):
        raise AssertionError("delete_project should not run without auth.")

    monkeypatch.setattr(projects_router, "delete_project", fail_delete_project)

    with TestClient(app) as client:
        response = client.delete(f"/cs/projects/{PROJECT_ID}")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing token"


def test_delete_cs_project_hides_unowned_project(monkeypatch):
    import cs.projects.router as projects_router

    async def fake_delete_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return False

    monkeypatch.setattr(projects_router, "delete_project", fake_delete_project)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.delete(f"/cs/projects/{PROJECT_ID}")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."


def test_delete_cs_project_allows_owned_project(monkeypatch):
    import cs.projects.router as projects_router

    async def fake_delete_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return True

    monkeypatch.setattr(projects_router, "delete_project", fake_delete_project)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.delete(f"/cs/projects/{PROJECT_ID}")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 204
    assert response.content == b""


def test_delete_project_verifies_ownership_before_deleting(monkeypatch):
    import cs.projects.service as project_service

    async def fake_get_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return None

    def fail_get_supabase_client():
        raise AssertionError("Supabase should not be called for an unowned project.")

    monkeypatch.setattr(project_service, "get_project", fake_get_project)
    monkeypatch.setattr(project_service, "get_supabase_client", fail_get_supabase_client)

    response = anyio.run(project_service.delete_project, "user-123", PROJECT_ID)

    assert response is False


def test_delete_project_cleans_up_owned_project_rows(monkeypatch):
    import cs.projects.service as project_service

    calls = []

    class FakeQuery:
        def __init__(self, table_name):
            self.table_name = table_name

        def delete(self):
            calls.append((self.table_name, "delete"))
            return self

        def eq(self, column, value):
            calls.append((self.table_name, "eq", column, value))
            return self

        def execute(self):
            data = [{"id": PROJECT_ID}] if self.table_name == "projects" else []
            return SimpleNamespace(data=data)

    class FakeClient:
        def table(self, table_name):
            return FakeQuery(table_name)

    async def fake_get_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return SimpleNamespace(id=project_id)

    monkeypatch.setattr(project_service, "get_project", fake_get_project)
    monkeypatch.setattr(project_service, "get_supabase_client", lambda: FakeClient())

    response = anyio.run(project_service.delete_project, "user-123", PROJECT_ID)

    assert response is True
    assert [call for call in calls if call[1] == "delete"] == [
        ("cs_edges", "delete"),
        ("cs_elements", "delete"),
        ("cs_screens", "delete"),
        ("project_metrics", "delete"),
        ("cs_jobs", "delete"),
        ("projects", "delete"),
    ]
    assert ("projects", "eq", "owner_id", "user-123") in calls


def test_patch_project_edge_resolves_owned_edge(monkeypatch):
    import cs.projects.router as projects_router

    async def fake_get_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == PROJECT_ID
        return SimpleNamespace(id=project_id, name="Demo")

    async def fake_resolve_edge_to_screen(*, project_id, edge_id, to_screen_id):
        assert project_id == PROJECT_ID
        assert edge_id == EDGE_ID
        assert to_screen_id == SCREEN_ID
        return EdgeResponse(
            id=edge_id,
            from_screen_id="screen-1",
            to_screen_id=to_screen_id,
            from_element_id="btn-settings",
            label="Settings",
            predicted_destination="Settings",
            resolved=True,
            confidence=1.0,
        )

    monkeypatch.setattr(projects_router, "get_project", fake_get_project)
    monkeypatch.setattr(projects_router, "resolve_edge_to_screen", fake_resolve_edge_to_screen)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.patch(
                f"/cs/projects/{PROJECT_ID}/edges/{EDGE_ID}",
                json={"to_screen_id": SCREEN_ID},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 200, response.text
    assert response.json()["to_screen_id"] == SCREEN_ID
    assert response.json()["label"] == "Settings"
    assert response.json()["resolved"] is True


def test_get_project_graph_logs_returned_json(monkeypatch):
    import cs.projects.router as projects_router

    emitted = []

    async def fake_get_project_graph(*, project_id, user_id):
        assert project_id == PROJECT_ID
        assert user_id == "user-123"
        return JobGraphResponse(
            nodes=[
                ScreenNode(
                    id="screen-1",
                    label="Home",
                    screen_id="home",
                    screenshot_url="https://example.com/home.png",
                )
            ],
            edges=[
                NavigationEdge(
                    id=EDGE_ID,
                    from_screen_id="screen-1",
                    to_screen_id=SCREEN_ID,
                    from_element_id="btn-settings",
                    hbbox={"x": 1, "y": 2, "width": 3, "height": 4},
                    label="Settings",
                )
            ],
            potential_edges=[],
        )

    def fake_emit(event):
        emitted.append(event)

    monkeypatch.setattr(projects_router, "get_project_graph", fake_get_project_graph)
    monkeypatch.setattr(projects_router, "emit", fake_emit)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.get(f"/cs/projects/{PROJECT_ID}/graph")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 200, response.text
    assert emitted
    assert emitted[0].event == "cs_project_graph_response"
    assert emitted[0].project_id == PROJECT_ID
    assert emitted[0].user_id == "user-123"
    assert emitted[0].response == response.json()
    assert emitted[0].response["edges"][0]["hbbox"] == {
        "x": 1.0,
        "y": 2.0,
        "width": 3.0,
        "height": 4.0,
    }


def test_delete_project_edge_hard_deletes_owned_edge(monkeypatch):
    import cs.projects.router as projects_router

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id, name="Demo")

    async def fake_delete_project_edge(*, project_id, edge_id):
        assert project_id == PROJECT_ID
        assert edge_id == EDGE_ID
        return True

    monkeypatch.setattr(projects_router, "get_project", fake_get_project)
    monkeypatch.setattr(projects_router, "delete_project_edge", fake_delete_project_edge)
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.delete(f"/cs/projects/{PROJECT_ID}/edges/{EDGE_ID}")
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 204
    assert response.content == b""


def test_resolve_project_edge_with_screen_uploads_and_returns_job(monkeypatch):
    import cs.projects.router as projects_router

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id, name="Demo")

    async def fake_create_job(app_name, image_data_list, project_id):
        assert app_name == "Demo"
        assert project_id == PROJECT_ID
        assert image_data_list[0].filename == "screen.png"
        return JobCreateResponse(job_id=UUID(JOB_ID))

    updates = []

    async def fake_update_job(job_id, values):
        updates.append((job_id, values))

    async def fake_resolve_edge_with_new_screen(
        *,
        project_id,
        edge_id,
        job_id,
        image_data,
        label,
        screen_type,
    ):
        assert project_id == PROJECT_ID
        assert edge_id == EDGE_ID
        assert job_id == JOB_ID
        assert image_data.data == b"png-bytes"
        assert label == "Settings"
        assert screen_type == "settings"
        return (
            ScreenNode(
                id=SCREEN_ID,
                label="Settings",
                screen_id="settings",
                screen_type="settings",
                screenshot_url="https://example.com/screen.png",
            ),
            EdgeResponse(
                id=edge_id,
                from_screen_id="screen-1",
                to_screen_id=SCREEN_ID,
                label="Settings",
                predicted_destination="Settings",
                resolved=True,
            ),
        )

    monkeypatch.setattr(projects_router, "get_project", fake_get_project)
    monkeypatch.setattr(projects_router, "create_job", fake_create_job)
    monkeypatch.setattr(projects_router, "_update_job", fake_update_job)
    monkeypatch.setattr(
        projects_router,
        "resolve_edge_with_new_screen",
        fake_resolve_edge_with_new_screen,
    )
    app.dependency_overrides[get_cs_user] = _fake_cs_user

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/cs/projects/{PROJECT_ID}/edges/{EDGE_ID}/resolve-with-screen",
                data={"label": "Settings", "type": "settings"},
                files={"image": ("screen.png", b"png-bytes", "image/png")},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 200, response.text
    assert response.json()["job_id"] == JOB_ID
    assert response.json()["screen"]["id"] == SCREEN_ID
    assert response.json()["edge"]["to_screen_id"] == SCREEN_ID
    assert updates[-1] == (JOB_ID, {"status": "complete", "processed_count": 1})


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
