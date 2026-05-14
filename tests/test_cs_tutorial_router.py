from types import SimpleNamespace

from fastapi.testclient import TestClient

from cs.auth import get_cs_user
from cs.tutorial.models import TutorialQueryResponse, TutorialScreen, TutorialStep
from main import app


PROJECT_ID = "22222222-2222-2222-2222-222222222222"


def _fake_cs_user():
    return SimpleNamespace(id="user-123")


def test_tutorial_query_rejects_empty_text():
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                f"/cs/projects/{PROJECT_ID}/tutorial-query",
                data={"text": "   "},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 400
    assert response.json()["detail"] == "text is required."


def test_tutorial_query_rejects_non_image_screenshot():
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                f"/cs/projects/{PROJECT_ID}/tutorial-query",
                data={"text": "Wo ist Größe?"},
                files={"screenshot": ("screen.txt", b"hello", "text/plain")},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 400
    assert response.json()["detail"] == "Upload is not an image."


def test_tutorial_query_returns_404_for_unowned_project(monkeypatch):
    import cs.tutorial.router as tutorial_router

    async def fake_generate_tutorial_query(**kwargs):
        assert kwargs["project_id"] == PROJECT_ID
        assert kwargs["user_id"] == "user-123"
        return None

    monkeypatch.setattr(tutorial_router, "generate_tutorial_query", fake_generate_tutorial_query)
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                f"/cs/projects/{PROJECT_ID}/tutorial-query",
                data={"text": "Wo ist Größe?"},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."


def test_tutorial_query_accepts_multipart_request(monkeypatch):
    import cs.tutorial.router as tutorial_router

    async def fake_generate_tutorial_query(**kwargs):
        assert kwargs["project_id"] == PROJECT_ID
        assert kwargs["user_id"] == "user-123"
        assert kwargs["text"] == "Wo ist Größe?"
        assert kwargs["current_screen_id"] == "screen-home"
        assert kwargs["screenshot_data"] == b"png"
        assert kwargs["screenshot_content_type"] == "image/png"
        assert kwargs["locale"] == "de"
        return TutorialQueryResponse(
            answer_text="So gelangst du zu Profil.",
            confidence=0.9,
            start_screen=TutorialScreen(id="screen-home", label="Home"),
            target_screen=TutorialScreen(id="screen-profile", label="Profil"),
            steps=[
                TutorialStep(
                    screen_id="screen-home",
                    screen_label="Home",
                    screenshot_url="https://example.com/home.png",
                    instruction="Tippe auf Einstellungen.",
                    action_element_id="icon_settings",
                    action_label="Einstellungen",
                    bbox={"x": 1, "y": 2, "width": 3, "height": 4},
                    edge_id="edge-1",
                )
            ],
            match_reason="Matched profile.",
        )

    monkeypatch.setattr(tutorial_router, "generate_tutorial_query", fake_generate_tutorial_query)
    app.dependency_overrides[get_cs_user] = _fake_cs_user
    try:
        with TestClient(app) as client:
            response = client.post(
                f"/cs/projects/{PROJECT_ID}/tutorial-query",
                data={
                    "text": "Wo ist Größe?",
                    "current_screen_id": "screen-home",
                    "locale": "de",
                },
                files={"screenshot": ("screen.png", b"png", "image/png")},
            )
    finally:
        app.dependency_overrides.pop(get_cs_user, None)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer_text"] == "So gelangst du zu Profil."
    assert body["target_screen"]["id"] == "screen-profile"
    assert body["steps"][0]["bbox"] == {"x": 1.0, "y": 2.0, "width": 3.0, "height": 4.0}
