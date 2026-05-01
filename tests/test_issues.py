from types import SimpleNamespace

from fastapi.testclient import TestClient

from auth import get_current_user
from issues.models import IssueCreateRequest, IssueListResponse, IssueResponse
from issues.service import NotionIssueService
from main import app


class FakeIssueService:
    def __init__(self):
        self.created = None
        self.listed = None

    async def create_issue(self, request, user):
        self.created = (request, user)
        return IssueResponse(
            id="notion-page-id",
            url="https://notion.so/notion-page-id",
            title=request.title,
            description=request.description,
            severity=request.severity,
            source=request.source,
            user_id=str(user.id),
            user_email=user.email,
        )

    async def list_issues(self, *, page_size, start_cursor, current_user_id=None):
        self.listed = {
            "page_size": page_size,
            "start_cursor": start_cursor,
            "current_user_id": current_user_id,
        }
        return IssueListResponse(
            issues=[
                IssueResponse(
                    id="notion-page-id",
                    title="Paywall button is stuck",
                    status="Open",
                    user_id="user-123",
                    user_email="user@example.com",
                )
            ]
        )


def _fake_user():
    return SimpleNamespace(id="user-123", email="user@example.com")


def test_create_issue_endpoint_uses_authenticated_user(client, monkeypatch):
    import issues.router as issues_router

    fake_service = FakeIssueService()
    monkeypatch.setattr(issues_router, "_issue_service", fake_service)
    app.dependency_overrides[get_current_user] = _fake_user

    response = client.post(
        "/issues",
        json={
            "title": "Paywall button is stuck",
            "description": "Tapping restore purchases spins forever.",
            "severity": "high",
            "source": "mobile",
            "app_version": "1.2.3",
            "platform": "ios",
            "metadata": {"screen": "settings"},
        },
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["id"] == "notion-page-id"
    assert data["user_id"] == "user-123"
    assert data["user_email"] == "user@example.com"
    assert fake_service.created[1].id == "user-123"


def test_list_issues_is_public_and_omits_submitter_identity(monkeypatch):
    import issues.router as issues_router

    fake_service = FakeIssueService()
    monkeypatch.setattr(issues_router, "_issue_service", fake_service)
    app.dependency_overrides.clear()

    try:
        with TestClient(app) as public_client:
            response = public_client.get(
                "/issues",
                params={"page_size": 25, "start_cursor": "abc"},
            )
    finally:
        app.dependency_overrides[get_current_user] = _fake_user

    assert response.status_code == 200, response.text
    data = response.json()
    assert "user_id" not in data["issues"][0]
    assert "user_email" not in data["issues"][0]
    assert fake_service.listed == {
        "page_size": 25,
        "start_cursor": "abc",
        "current_user_id": None,
    }


def test_issues_endpoints_require_authorization(monkeypatch):
    import issues.router as issues_router

    monkeypatch.setattr(issues_router, "_issue_service", FakeIssueService())
    app.dependency_overrides.clear()

    try:
        with TestClient(app) as unauthenticated_client:
            response = unauthenticated_client.post(
                "/issues",
                json={"title": "Broken", "description": "No auth header"},
            )
    finally:
        app.dependency_overrides[get_current_user] = _fake_user

    assert response.status_code == 401


def test_notion_create_payload_uses_data_source_and_authenticated_user(monkeypatch):
    monkeypatch.setenv("NOTION_ISSUES_DATA_SOURCE_ID", "data-source-id")

    service = NotionIssueService()
    schema = {
        "properties": {
            "Name": {"type": "title"},
            "Description": {"type": "rich_text"},
            "Severity": {"type": "select"},
            "Source": {"type": "select"},
            "User ID": {"type": "rich_text"},
            "User Email": {"type": "email"},
            "App Version": {"type": "rich_text"},
            "Platform": {"type": "select"},
            "Metadata": {"type": "rich_text"},
        }
    }
    request = {
        "title": "Crash on launch",
        "description": "The app closes before the home screen appears.",
        "severity": "critical",
        "source": "mobile",
        "app_version": "2.0.0",
        "platform": "android",
        "metadata": {"device": "Pixel"},
    }

    properties = service._build_create_properties(
        schema,
        request=IssueCreateRequest(**request),
        user=_fake_user(),
    )

    assert properties["Name"]["title"][0]["text"]["content"] == "Crash on launch"
    assert properties["User ID"]["rich_text"][0]["text"]["content"] == "user-123"
    assert properties["User Email"]["email"] == "user@example.com"
    assert properties["Severity"]["select"]["name"] == "Critical"
    assert properties["Platform"]["select"]["name"] == "Android"
