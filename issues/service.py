import json
import logging
import os
from datetime import datetime
from typing import Any, Callable

import httpx
from fastapi import HTTPException, status

from issues.models import IssueCreateRequest, IssueListResponse, IssueResponse

logger = logging.getLogger(__name__)

NOTION_API_BASE_URL = "https://api.notion.com/v1"
DEFAULT_NOTION_VERSION = "2026-03-11"

TITLE_PROPERTY_ENV = "NOTION_ISSUES_TITLE_PROPERTY"
DESCRIPTION_PROPERTY_ENV = "NOTION_ISSUES_DESCRIPTION_PROPERTY"
STATUS_PROPERTY_ENV = "NOTION_ISSUES_STATUS_PROPERTY"
SEVERITY_PROPERTY_ENV = "NOTION_ISSUES_SEVERITY_PROPERTY"
SOURCE_PROPERTY_ENV = "NOTION_ISSUES_SOURCE_PROPERTY"
USER_ID_PROPERTY_ENV = "NOTION_ISSUES_USER_ID_PROPERTY"
USER_EMAIL_PROPERTY_ENV = "NOTION_ISSUES_USER_EMAIL_PROPERTY"
APP_VERSION_PROPERTY_ENV = "NOTION_ISSUES_APP_VERSION_PROPERTY"
PLATFORM_PROPERTY_ENV = "NOTION_ISSUES_PLATFORM_PROPERTY"
METADATA_PROPERTY_ENV = "NOTION_ISSUES_METADATA_PROPERTY"

DEFAULT_PROPERTY_NAMES = {
    TITLE_PROPERTY_ENV: ("Title", "Name", "Issue"),
    DESCRIPTION_PROPERTY_ENV: ("Description", "Details", "Body"),
    STATUS_PROPERTY_ENV: ("Status",),
    SEVERITY_PROPERTY_ENV: ("Severity", "Priority"),
    SOURCE_PROPERTY_ENV: ("Source",),
    USER_ID_PROPERTY_ENV: ("User ID", "Supabase User ID", "UserId"),
    USER_EMAIL_PROPERTY_ENV: ("User Email", "Email"),
    APP_VERSION_PROPERTY_ENV: ("App Version", "Version"),
    PLATFORM_PROPERTY_ENV: ("Platform",),
    METADATA_PROPERTY_ENV: ("Metadata", "Context"),
}


class NotionIssueService:
    def __init__(
        self,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
    ) -> None:
        self._client_factory = client_factory

    async def create_issue(self, request: IssueCreateRequest, user: Any) -> IssueResponse:
        schema = await self._retrieve_data_source()
        properties = self._build_create_properties(schema, request, user)
        payload: dict[str, Any] = {
            "parent": {
                "type": "data_source_id",
                "data_source_id": self._data_source_id(),
            },
            "properties": properties,
            "children": [
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [
                            {
                                "type": "text",
                                "text": {"content": request.description[:2000]},
                            }
                        ]
                    },
                }
            ],
        }

        response = await self._request("POST", "/pages", json=payload)
        return self._page_to_issue(response)

    async def list_issues(
        self,
        *,
        page_size: int,
        start_cursor: str | None,
        current_user_id: str | None = None,
    ) -> IssueListResponse:
        schema = await self._retrieve_data_source()
        body: dict[str, Any] = {
            "page_size": page_size,
            "sorts": [{"timestamp": "created_time", "direction": "descending"}],
        }
        if start_cursor:
            body["start_cursor"] = start_cursor

        if current_user_id:
            user_id_property = self._find_property_name(schema, USER_ID_PROPERTY_ENV)
            if not user_id_property:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Notion issues data source needs a User ID property for user filtering",
                )
            body["filter"] = {
                "property": user_id_property,
                "rich_text": {"equals": current_user_id},
            }

        response = await self._request(
            "POST",
            f"/data_sources/{self._data_source_id()}/query",
            json=body,
        )
        return IssueListResponse(
            issues=[self._page_to_issue(page) for page in response.get("results", [])],
            has_more=response.get("has_more", False),
            next_cursor=response.get("next_cursor"),
        )

    async def _retrieve_data_source(self) -> dict[str, Any]:
        return await self._request("GET", f"/data_sources/{self._data_source_id()}")

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        self._validate_config()
        try:
            async with self._client_factory(
                base_url=NOTION_API_BASE_URL,
                headers=self._headers(),
                timeout=15.0,
            ) as client:
                response = await client.request(method, path, **kwargs)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            logger.warning(
                "Notion API returned an error",
                extra={"status_code": status_code, "path": path},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Issue service is currently unavailable",
            ) from exc
        except httpx.HTTPError as exc:
            logger.exception("Notion API request failed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Issue service is currently unavailable",
            ) from exc

    def _build_create_properties(
        self,
        schema: dict[str, Any],
        request: IssueCreateRequest,
        user: Any,
    ) -> dict[str, Any]:
        properties: dict[str, Any] = {}
        title_property = self._find_title_property_name(schema)
        properties[title_property] = self._title(request.title)

        self._maybe_add_property(
            properties,
            schema,
            DESCRIPTION_PROPERTY_ENV,
            request.description,
            preferred_type="rich_text",
        )
        self._maybe_add_property(
            properties,
            schema,
            SEVERITY_PROPERTY_ENV,
            self._notion_select_label(request.severity),
        )
        self._maybe_add_property(properties, schema, SOURCE_PROPERTY_ENV, request.source)
        self._maybe_add_property(
            properties,
            schema,
            USER_ID_PROPERTY_ENV,
            self._user_id(user),
            preferred_type="rich_text",
        )
        self._maybe_add_property(
            properties,
            schema,
            USER_EMAIL_PROPERTY_ENV,
            self._user_email(user),
            preferred_type="email",
        )
        self._maybe_add_property(
            properties,
            schema,
            APP_VERSION_PROPERTY_ENV,
            request.app_version,
            preferred_type="rich_text",
        )
        self._maybe_add_property(
            properties,
            schema,
            PLATFORM_PROPERTY_ENV,
            self._notion_platform_label(request.platform),
        )
        if request.metadata:
            self._maybe_add_property(
                properties,
                schema,
                METADATA_PROPERTY_ENV,
                json.dumps(request.metadata, sort_keys=True),
                preferred_type="rich_text",
            )

        return properties

    def _maybe_add_property(
        self,
        properties: dict[str, Any],
        schema: dict[str, Any],
        env_var: str,
        value: str | None,
        preferred_type: str | None = None,
    ) -> None:
        if value is None:
            return

        name = self._find_property_name(schema, env_var)
        if not name:
            return

        notion_type = schema["properties"][name]["type"]
        if preferred_type and notion_type == preferred_type:
            properties[name] = self._property_value(notion_type, value)
            return
        if notion_type in {"rich_text", "select", "status", "email", "url", "phone_number"}:
            properties[name] = self._property_value(notion_type, value)

    def _property_value(self, notion_type: str, value: str) -> dict[str, Any]:
        if notion_type == "rich_text":
            return {"rich_text": [{"type": "text", "text": {"content": value[:2000]}}]}
        if notion_type in {"select", "status"}:
            return {notion_type: {"name": value}}
        if notion_type == "email":
            return {"email": value}
        if notion_type == "url":
            return {"url": value}
        if notion_type == "phone_number":
            return {"phone_number": value}
        return {"rich_text": [{"type": "text", "text": {"content": value[:2000]}}]}

    def _title(self, value: str) -> dict[str, Any]:
        return {"title": [{"type": "text", "text": {"content": value[:2000]}}]}

    def _notion_select_label(self, value: str) -> str:
        return value[:1].upper() + value[1:] if value else value

    def _notion_platform_label(self, value: str | None) -> str | None:
        if value is None:
            return None
        labels = {
            "ios": "iOS",
            "android": "Android",
            "web": "Web",
            "mobile web": "Mobile Web",
            "desktop - windows": "Desktop - Windows",
            "desktop - macos": "Desktop - macOS",
            "desktop - linux": "Desktop - Linux",
        }
        return labels.get(value.lower(), value)

    def _page_to_issue(self, page: dict[str, Any]) -> IssueResponse:
        properties = page.get("properties", {})
        return IssueResponse(
            id=page.get("id", ""),
            url=page.get("url"),
            title=self._extract_title(properties),
            description=self._extract_first_property(properties, DESCRIPTION_PROPERTY_ENV),
            status=self._extract_first_property(properties, STATUS_PROPERTY_ENV),
            severity=self._extract_first_property(properties, SEVERITY_PROPERTY_ENV),
            source=self._extract_first_property(properties, SOURCE_PROPERTY_ENV),
            user_id=self._extract_first_property(properties, USER_ID_PROPERTY_ENV),
            user_email=self._extract_first_property(properties, USER_EMAIL_PROPERTY_ENV),
            app_version=self._extract_first_property(properties, APP_VERSION_PROPERTY_ENV),
            platform=self._extract_first_property(properties, PLATFORM_PROPERTY_ENV),
            created_time=self._parse_datetime(page.get("created_time")),
            last_edited_time=self._parse_datetime(page.get("last_edited_time")),
        )

    def _extract_title(self, properties: dict[str, Any]) -> str:
        for value in properties.values():
            if value.get("type") == "title":
                return self._plain_text(value.get("title", []))
        return ""

    def _extract_first_property(self, properties: dict[str, Any], env_var: str) -> str | None:
        for name in self._candidate_names(env_var):
            if name in properties:
                return self._extract_property_value(properties[name])
        return None

    def _extract_property_value(self, value: dict[str, Any]) -> str | None:
        notion_type = value.get("type")
        if notion_type == "title":
            return self._plain_text(value.get("title", []))
        if notion_type == "rich_text":
            return self._plain_text(value.get("rich_text", []))
        if notion_type in {"select", "status"}:
            option = value.get(notion_type)
            return option.get("name") if option else None
        if notion_type in {"email", "url", "phone_number"}:
            return value.get(notion_type)
        if notion_type == "number":
            number = value.get("number")
            return str(number) if number is not None else None
        if notion_type == "checkbox":
            checkbox = value.get("checkbox")
            return str(checkbox) if checkbox is not None else None
        if notion_type == "date":
            date_value = value.get("date") or {}
            return date_value.get("start")
        return None

    def _plain_text(self, rich_text: list[dict[str, Any]]) -> str:
        return "".join(item.get("plain_text", "") for item in rich_text)

    def _find_title_property_name(self, schema: dict[str, Any]) -> str:
        configured = os.getenv(TITLE_PROPERTY_ENV)
        properties = schema.get("properties", {})
        if (
            configured
            and configured in properties
            and properties[configured].get("type") == "title"
        ):
            return configured
        for name, prop in properties.items():
            if prop.get("type") == "title":
                return name
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Notion issues data source needs a title property",
        )

    def _find_property_name(self, schema: dict[str, Any], env_var: str) -> str | None:
        properties = schema.get("properties", {})
        for name in self._candidate_names(env_var):
            if name in properties:
                return name
        return None

    def _candidate_names(self, env_var: str) -> tuple[str, ...]:
        configured = os.getenv(env_var)
        defaults = DEFAULT_PROPERTY_NAMES.get(env_var, ())
        return (configured, *defaults) if configured else defaults

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key()}",
            "Content-Type": "application/json",
            "Notion-Version": os.getenv("NOTION_VERSION", DEFAULT_NOTION_VERSION),
        }

    def _validate_config(self) -> None:
        if not self._api_key() or not self._data_source_id():
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Notion issue service is not configured",
            )

    def _api_key(self) -> str:
        return os.getenv("NOTION_API_KEY", "")

    def _data_source_id(self) -> str:
        return os.getenv("NOTION_ISSUES_DATA_SOURCE_ID", "")

    def _user_id(self, user: Any) -> str:
        return str(getattr(user, "id", ""))

    def _user_email(self, user: Any) -> str | None:
        email = getattr(user, "email", None)
        return str(email) if email else None

    def _parse_datetime(self, value: str | None) -> datetime | None:
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
