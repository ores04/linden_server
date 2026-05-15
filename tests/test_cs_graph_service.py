from types import SimpleNamespace

import anyio

from cs.graph.service import (
    _should_attempt_edge_resolution,
    _update_edge_resolutions,
    delete_edge,
    resolve_edge_to_screen,
)


def test_should_attempt_edge_resolution_skips_current_screen_updates():
    assert not _should_attempt_edge_resolution(
        {"predicted_destination": "Refreshes current screen"}
    )
    assert not _should_attempt_edge_resolution(
        {"predicted_destination": "Reloads current page"}
    )


def test_should_attempt_edge_resolution_keeps_screen_like_destinations():
    assert _should_attempt_edge_resolution({"predicted_destination": "Settings"})
    assert _should_attempt_edge_resolution({"predicted_destination": "Voice input"})
    assert _should_attempt_edge_resolution({"predicted_destination": "Food entry details"})


def test_project_graph_fills_edge_hbbox_from_connected_element(monkeypatch):
    import cs.graph.service as graph_service

    async def fake_get_project(*, user_id, project_id):
        assert user_id == "user-123"
        assert project_id == "project-1"
        return SimpleNamespace(id=project_id)

    async def fake_fetch_job_ids_for_project(project_id):
        assert project_id == "project-1"
        return ["job-1"]

    async def fake_fetch_screens(job_id):
        assert job_id == "job-1"
        return [
            {
                "id": "screen-1",
                "job_id": job_id,
                "screen_id": "home",
                "label": "Home",
                "screen_type": "home",
                "platform": "ios",
                "screenshot_url": "https://example.com/home.png",
            },
            {
                "id": "screen-2",
                "job_id": job_id,
                "screen_id": "settings",
                "label": "Settings",
                "screen_type": "settings",
                "platform": "ios",
                "screenshot_url": "https://example.com/settings.png",
            },
        ]

    async def fake_fetch_edges(screen_ids):
        assert screen_ids == ["screen-1", "screen-2"]
        return [
            {
                "id": "edge-1",
                "from_screen_id": "screen-1",
                "from_element_id": "btn-settings",
                "to_screen_id": "screen-2",
                "predicted_destination": "Settings",
                "resolved": True,
                "confidence": 0.9,
            }
        ]

    async def fake_fetch_element_bboxes(screen_ids):
        assert screen_ids == ["screen-1", "screen-2"]
        return {
            ("screen-1", "btn-settings"): graph_service.HighlightBbox(
                x=10,
                y=20,
                width=30,
                height=40,
            )
        }

    monkeypatch.setattr(graph_service, "get_project", fake_get_project)
    monkeypatch.setattr(graph_service, "_fetch_job_ids_for_project", fake_fetch_job_ids_for_project)
    monkeypatch.setattr(graph_service, "_fetch_screens", fake_fetch_screens)
    monkeypatch.setattr(graph_service, "_fetch_edges", fake_fetch_edges)
    monkeypatch.setattr(graph_service, "_fetch_element_bboxes", fake_fetch_element_bboxes)

    async def run_get_project_graph():
        return await graph_service.get_project_graph(project_id="project-1", user_id="user-123")

    graph = anyio.run(run_get_project_graph)

    assert graph is not None
    assert graph.edges[0].hbbox is not None
    assert graph.edges[0].hbbox.model_dump() == {
        "x": 10.0,
        "y": 20.0,
        "width": 30.0,
        "height": 40.0,
    }


def test_update_edge_resolutions_updates_existing_rows(monkeypatch):
    import cs.graph.service as graph_service

    calls = []

    class FakeQuery:
        def __init__(self, table_name):
            self.table_name = table_name

        def update(self, values):
            calls.append((self.table_name, "update", values))
            return self

        def eq(self, column, value):
            calls.append((self.table_name, "eq", column, value))
            return self

        def execute(self):
            calls.append((self.table_name, "execute"))

    class FakeClient:
        def table(self, table_name):
            return FakeQuery(table_name)

    monkeypatch.setattr(graph_service, "get_supabase_client", lambda: FakeClient())

    anyio.run(
        _update_edge_resolutions,
        [
            {
                "id": "edge-1",
                "confidence": 0.8,
                "resolved": True,
                "to_screen_id": "screen-2",
            }
        ],
    )

    assert calls == [
        (
            "cs_edges",
            "update",
            {"confidence": 0.8, "resolved": True, "to_screen_id": "screen-2"},
        ),
        ("cs_edges", "eq", "id", "edge-1"),
        ("cs_edges", "execute"),
    ]


def test_resolve_edge_to_screen_updates_owned_project_edge(monkeypatch):
    import cs.graph.service as graph_service

    calls = []
    rows_by_table = {
        "cs_screens": [{"id": "screen-2", "project_id": "project-1", "archived": False}],
        "cs_edges": [
            {
                "id": "edge-1",
                "project_id": "project-1",
                "from_screen_id": "screen-1",
                "from_element_id": "btn-settings",
                "to_screen_id": None,
                "predicted_destination": "Settings",
                "resolved": False,
                "confidence": None,
            }
        ],
    }

    class FakeQuery:
        def __init__(self, table_name):
            self.table_name = table_name
            self.updates = None

        def select(self, fields):
            calls.append((self.table_name, "select", fields))
            return self

        def update(self, values):
            calls.append((self.table_name, "update", values))
            self.updates = values
            return self

        def eq(self, column, value):
            calls.append((self.table_name, "eq", column, value))
            return self

        def limit(self, value):
            calls.append((self.table_name, "limit", value))
            return self

        def execute(self):
            if self.table_name == "cs_edges" and self.updates is not None:
                row = rows_by_table["cs_edges"][0] | self.updates
                rows_by_table["cs_edges"][0] = row
                return type("Response", (), {"data": [row]})()
            return type("Response", (), {"data": rows_by_table[self.table_name]})()

    class FakeClient:
        def table(self, table_name):
            return FakeQuery(table_name)

    monkeypatch.setattr(graph_service, "get_supabase_client", lambda: FakeClient())

    async def run_resolve():
        return await resolve_edge_to_screen(
            project_id="project-1",
            edge_id="edge-1",
            to_screen_id="screen-2",
        )

    edge = anyio.run(run_resolve)

    assert edge is not None
    assert edge.to_screen_id == "screen-2"
    assert edge.resolved is True
    assert edge.label == "Settings"
    assert ("cs_edges", "update", {"to_screen_id": "screen-2", "resolved": True, "confidence": 1.0}) in calls
    assert ("cs_edges", "eq", "project_id", "project-1") in calls


def test_delete_edge_hard_deletes_project_edge(monkeypatch):
    import cs.graph.service as graph_service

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
            return type("Response", (), {"data": [{"id": "edge-1"}]})()

    class FakeClient:
        def table(self, table_name):
            return FakeQuery(table_name)

    monkeypatch.setattr(graph_service, "get_supabase_client", lambda: FakeClient())

    async def run_delete():
        return await delete_edge(project_id="project-1", edge_id="edge-1")

    deleted = anyio.run(run_delete)

    assert deleted is True
    assert calls == [
        ("cs_edges", "delete"),
        ("cs_edges", "eq", "id", "edge-1"),
        ("cs_edges", "eq", "project_id", "project-1"),
    ]
