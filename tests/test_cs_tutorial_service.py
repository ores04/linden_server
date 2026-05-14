from types import SimpleNamespace

import anyio

from cs.tutorial.models import TutorialStep
from cs.tutorial.service import (
    _Edge,
    _Element,
    _GraphContext,
    _Screen,
    generate_tutorial_query,
)


def _screen(
    screen_id: str,
    label: str,
    *,
    logical_id: str | None = None,
    raw_json: dict | None = None,
) -> _Screen:
    return _Screen(
        id=screen_id,
        label=label,
        screen_id=logical_id or label.lower().replace(" ", "_"),
        screen_type="settings",
        screenshot_url=f"https://example.com/{screen_id}.png",
        raw_json=raw_json or {},
    )


def _context(*, with_edges: bool = True) -> _GraphContext:
    home = _screen(
        "screen-home",
        "Journal",
        logical_id="journal_feed",
        raw_json={"elements": [{"label": "Settings", "predicted_action": "opens_settings"}]},
    )
    settings = _screen(
        "screen-settings",
        "Settings",
        logical_id="settings",
        raw_json={"elements": [{"label": "Profile", "predicted_action": "opens_profile"}]},
    )
    profile = _screen(
        "screen-profile",
        "Profile Body Details",
        logical_id="profile_body_details",
        raw_json={"elements": [{"label": "Height", "predicted_action": "edit_height"}]},
    )
    elements = {
        ("screen-home", "icon_settings"): _Element(
            id="element-settings",
            screen_id="screen-home",
            element_id="icon_settings",
            type="icon_button",
            label="Settings",
            bbox={"x": 900.0, "y": 80.0, "width": 40.0, "height": 40.0},
            predicted_action="opens_settings",
            leads_to_description="Settings",
        ),
        ("screen-settings", "row_profile"): _Element(
            id="element-profile",
            screen_id="screen-settings",
            element_id="row_profile",
            type="list_item",
            label="Profile",
            bbox={"x": 20.0, "y": 120.0, "width": 900.0, "height": 64.0},
            predicted_action="opens_profile",
            leads_to_description="Profile Body Details",
        ),
    }
    edges = []
    if with_edges:
        edges = [
            _Edge(
                id="edge-settings",
                from_screen_id="screen-home",
                from_element_id="icon_settings",
                to_screen_id="screen-settings",
                predicted_destination="Settings",
                resolved=True,
                confidence=1.0,
            ),
            _Edge(
                id="edge-profile",
                from_screen_id="screen-settings",
                from_element_id="row_profile",
                to_screen_id="screen-profile",
                predicted_destination="Profile Body Details",
                resolved=True,
                confidence=1.0,
            ),
        ]
    return _GraphContext(
        screens={screen.id: screen for screen in (home, settings, profile)},
        elements_by_screen={
            "screen-home": [elements[("screen-home", "icon_settings")]],
            "screen-settings": [elements[("screen-settings", "row_profile")]],
            "screen-profile": [],
        },
        elements_by_key=elements,
        edges=edges,
    )


def test_tutorial_query_matches_german_height_question_to_profile(monkeypatch):
    import cs.tutorial.service as tutorial_service

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id, owner_id=user_id)

    async def fake_fetch_context(project_id):
        return _context()

    async def no_llm_rerank(*args, **kwargs):
        return None

    async def no_embedding(*args, **kwargs):
        return {}

    async def keep_instructions(steps, *, query, locale):
        return steps

    monkeypatch.setattr(tutorial_service, "get_project", fake_get_project)
    monkeypatch.setattr(tutorial_service, "_fetch_graph_context", fake_fetch_context)
    monkeypatch.setattr(tutorial_service, "_llm_rerank_target", no_llm_rerank)
    monkeypatch.setattr(tutorial_service, "_embedding_scores", no_embedding)
    monkeypatch.setattr(tutorial_service, "_rewrite_step_instructions", keep_instructions)

    async def run_query():
        return await generate_tutorial_query(
            project_id="project-1",
            user_id="user-1",
            text="Wo kann ich meine Größe ändern?",
            current_screen_id="screen-home",
        )

    response = anyio.run(run_query)

    assert response is not None
    assert response.target_screen is not None
    assert response.target_screen.id == "screen-profile"
    assert response.start_screen is not None
    assert response.start_screen.id == "screen-home"
    assert response.needs_clarification is False
    assert [step.edge_id for step in response.steps] == ["edge-settings", "edge-profile", None]
    assert response.steps[0].bbox == {"x": 900.0, "y": 80.0, "width": 40.0, "height": 40.0}


def test_tutorial_query_defaults_start_to_target_without_current_context(monkeypatch):
    import cs.tutorial.service as tutorial_service

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id)

    async def fake_fetch_context(project_id):
        return _context()

    async def no_llm_rerank(*args, **kwargs):
        return None

    async def no_embedding(*args, **kwargs):
        return {}

    async def keep_instructions(steps, *, query, locale):
        return steps

    monkeypatch.setattr(tutorial_service, "get_project", fake_get_project)
    monkeypatch.setattr(tutorial_service, "_fetch_graph_context", fake_fetch_context)
    monkeypatch.setattr(tutorial_service, "_llm_rerank_target", no_llm_rerank)
    monkeypatch.setattr(tutorial_service, "_embedding_scores", no_embedding)
    monkeypatch.setattr(tutorial_service, "_rewrite_step_instructions", keep_instructions)

    async def run_query():
        return await generate_tutorial_query(
            project_id="project-1",
            user_id="user-1",
            text="height",
        )

    response = anyio.run(run_query)

    assert response is not None
    assert response.start_screen == response.target_screen
    assert len(response.steps) == 1
    assert "richtigen Bildschirm" in response.steps[0].instruction


def test_tutorial_query_uses_transient_screenshot_to_match_current_screen(monkeypatch):
    import cs.tutorial.service as tutorial_service

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id)

    async def fake_fetch_context(project_id):
        return _context()

    async def fake_analyze_screenshot(data, content_type):
        assert data == b"png"
        assert content_type == "image/png"
        return {"label": "Journal", "elements": [{"label": "Settings"}]}

    async def no_llm_rerank(*args, **kwargs):
        return None

    async def no_embedding(*args, **kwargs):
        return {}

    async def keep_instructions(steps, *, query, locale):
        return steps

    monkeypatch.setattr(tutorial_service, "get_project", fake_get_project)
    monkeypatch.setattr(tutorial_service, "_fetch_graph_context", fake_fetch_context)
    monkeypatch.setattr(tutorial_service, "analyze_screenshot", fake_analyze_screenshot)
    monkeypatch.setattr(tutorial_service, "_llm_rerank_target", no_llm_rerank)
    monkeypatch.setattr(tutorial_service, "_embedding_scores", no_embedding)
    monkeypatch.setattr(tutorial_service, "_rewrite_step_instructions", keep_instructions)

    async def run_query():
        return await generate_tutorial_query(
            project_id="project-1",
            user_id="user-1",
            text="height",
            screenshot_data=b"png",
            screenshot_content_type="image/png",
        )

    response = anyio.run(run_query)

    assert response is not None
    assert response.start_screen is not None
    assert response.start_screen.id == "screen-home"
    assert response.steps[0].edge_id == "edge-settings"


def test_tutorial_query_returns_target_fallback_when_no_path_exists(monkeypatch):
    import cs.tutorial.service as tutorial_service

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id)

    async def fake_fetch_context(project_id):
        return _context(with_edges=False)

    async def no_llm_rerank(*args, **kwargs):
        return None

    async def no_embedding(*args, **kwargs):
        return {}

    async def keep_instructions(steps, *, query, locale):
        return steps

    monkeypatch.setattr(tutorial_service, "get_project", fake_get_project)
    monkeypatch.setattr(tutorial_service, "_fetch_graph_context", fake_fetch_context)
    monkeypatch.setattr(tutorial_service, "_llm_rerank_target", no_llm_rerank)
    monkeypatch.setattr(tutorial_service, "_embedding_scores", no_embedding)
    monkeypatch.setattr(tutorial_service, "_rewrite_step_instructions", keep_instructions)

    async def run_query():
        return await generate_tutorial_query(
            project_id="project-1",
            user_id="user-1",
            text="height",
            current_screen_id="screen-home",
        )

    response = anyio.run(run_query)

    assert response is not None
    assert response.needs_clarification is True
    assert response.target_screen is not None
    assert response.steps == [
        TutorialStep(
            screen_id="screen-profile",
            screen_label="Profile Body Details",
            screenshot_url="https://example.com/screen-profile.png",
            instruction="Auf Profile Body Details kannst du die gewünschte Aktion ausführen.",
        )
    ]


def test_tutorial_query_returns_no_target_when_no_candidate_matches(monkeypatch):
    import cs.tutorial.service as tutorial_service

    async def fake_get_project(*, user_id, project_id):
        return SimpleNamespace(id=project_id)

    async def fake_fetch_context(project_id):
        return _context()

    async def no_llm_rerank(*args, **kwargs):
        return None

    async def no_embedding(*args, **kwargs):
        return {}

    monkeypatch.setattr(tutorial_service, "get_project", fake_get_project)
    monkeypatch.setattr(tutorial_service, "_fetch_graph_context", fake_fetch_context)
    monkeypatch.setattr(tutorial_service, "_llm_rerank_target", no_llm_rerank)
    monkeypatch.setattr(tutorial_service, "_embedding_scores", no_embedding)

    async def run_query():
        return await generate_tutorial_query(
            project_id="project-1",
            user_id="user-1",
            text="Wo finde ich meine Rechnung?",
        )

    response = anyio.run(run_query)

    assert response is not None
    assert response.needs_clarification is True
    assert response.target_screen is None
    assert response.steps == []
    assert response.match_reason == "No candidate screen matched the question."
