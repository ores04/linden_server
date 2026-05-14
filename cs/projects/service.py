import asyncio

from cs.projects.models import ProjectMetricsResponse, ProjectResponse, ScreenResponse
from cs.supabase_client import get_supabase_client

_PROJECT_FIELDS = (
    "id,name,created_at,updated_at,subtitle,status,screen_count,"
    "open_edge_count,accent,thumbnail_screen_ids,last_job_id,error_message"
)

_METRICS_FIELDS = (
    "id,project_id,period_start,period_end,screens_indexed,questions_answered,"
    "avg_answer_ms,p95_answer_ms,edges_total,open_edges,edges_resolved,"
    "flagged_answers,answer_success_rate,indexing_jobs_total,indexing_jobs_failed,"
    "avg_indexing_seconds,storage_bytes,upload_count,cost_cents,currency,"
    "created_at,updated_at"
)


def _row_to_project(r: dict) -> ProjectResponse:
    return ProjectResponse(
        id=r["id"],
        name=r["name"],
        created_at=r["created_at"],
        updated_at=r["updated_at"],
        subtitle=r.get("subtitle"),
        status=r.get("status"),
        screen_count=r.get("screen_count") or 0,
        open_edge_count=r.get("open_edge_count") or 0,
        accent=r.get("accent"),
        thumbnail_screen_ids=r.get("thumbnail_screen_ids"),
        last_job_id=r.get("last_job_id"),
        error_message=r.get("error_message"),
    )


async def create_project(user_id: str, name: str, subtitle: str | None, accent: str | None) -> ProjectResponse:
    row: dict = {"owner_id": user_id, "name": name.strip()}
    if subtitle is not None:
        row["subtitle"] = subtitle.strip() or None
    if accent is not None:
        row["accent"] = accent.strip() or None

    def _insert() -> dict:
        result = get_supabase_client().table("projects").insert(row).execute()
        return result.data[0]

    return _row_to_project(await asyncio.to_thread(_insert))


async def get_project(user_id: str, project_id: str) -> ProjectResponse | None:
    def _query() -> dict | None:
        result = (
            get_supabase_client()
            .table("projects")
            .select(_PROJECT_FIELDS)
            .eq("id", project_id)
            .eq("owner_id", user_id)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None

    row = await asyncio.to_thread(_query)
    return _row_to_project(row) if row else None


async def list_projects(user_id: str) -> list[ProjectResponse]:
    def _query() -> list[dict]:
        result = (
            get_supabase_client()
            .table("projects")
            .select(_PROJECT_FIELDS)
            .eq("owner_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        return result.data or []

    rows = await asyncio.to_thread(_query)
    return [_row_to_project(r) for r in rows]


async def delete_project(user_id: str, project_id: str) -> bool:
    if await get_project(user_id=user_id, project_id=project_id) is None:
        return False

    def _delete() -> bool:
        client = get_supabase_client()
        client.table("cs_edges").delete().eq("project_id", project_id).execute()
        client.table("cs_elements").delete().eq("project_id", project_id).execute()
        client.table("cs_screens").delete().eq("project_id", project_id).execute()
        client.table("project_metrics").delete().eq("project_id", project_id).execute()
        client.table("cs_jobs").delete().eq("project_id", project_id).execute()
        result = (
            client.table("projects")
            .delete()
            .eq("id", project_id)
            .eq("owner_id", user_id)
            .execute()
        )
        return bool(result.data or [])

    return await asyncio.to_thread(_delete)


def _row_to_screen(r: dict) -> ScreenResponse:
    return ScreenResponse(
        id=r["id"],
        screen_id=r.get("screen_id"),
        label=r.get("label"),
        screen_type=r.get("screen_type"),
        platform=r.get("platform"),
        screenshot_url=r.get("screenshot_url"),
        archived=r.get("archived") or False,
        created_at=r["created_at"],
    )


async def get_screen(project_id: str, screen_db_id: str) -> ScreenResponse | None:
    def _query() -> dict | None:
        result = (
            get_supabase_client()
            .table("cs_screens")
            .select("id,screen_id,label,screen_type,platform,screenshot_url,archived,created_at")
            .eq("id", screen_db_id)
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None

    row = await asyncio.to_thread(_query)
    return _row_to_screen(row) if row else None


async def update_screen(
    project_id: str,
    screen_db_id: str,
    *,
    label: str | None = None,
    screen_type: str | None = None,
    screenshot_url: str | None = None,
) -> ScreenResponse | None:
    updates: dict = {}
    if label is not None:
        updates["label"] = label
    if screen_type is not None:
        updates["screen_type"] = screen_type
    if screenshot_url is not None:
        updates["screenshot_url"] = screenshot_url

    if not updates:
        return await get_screen(project_id, screen_db_id)

    def _update() -> dict | None:
        result = (
            get_supabase_client()
            .table("cs_screens")
            .update(updates)
            .eq("id", screen_db_id)
            .eq("project_id", project_id)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None

    row = await asyncio.to_thread(_update)
    return _row_to_screen(row) if row else None


async def archive_screen(project_id: str, screen_db_id: str) -> bool:
    def _archive() -> int:
        result = (
            get_supabase_client()
            .table("cs_screens")
            .update({"archived": True})
            .eq("id", screen_db_id)
            .eq("project_id", project_id)
            .execute()
        )
        return len(result.data or [])

    count = await asyncio.to_thread(_archive)
    if count == 0:
        return False
    await detach_screen_edges(screen_db_id)
    return True


async def detach_screen_edges(screen_db_id: str) -> None:
    detach = {"resolved": False, "to_screen_id": None}

    def _query() -> None:
        client = get_supabase_client()
        client.table("cs_edges").update(detach).eq("from_screen_id", screen_db_id).execute()
        client.table("cs_edges").update(detach).eq("to_screen_id", screen_db_id).execute()

    await asyncio.to_thread(_query)


async def get_project_metrics(user_id: str, project_id: str) -> list[ProjectMetricsResponse] | None:
    # Verify ownership first
    if await get_project(user_id, project_id) is None:
        return None

    def _query() -> list[dict]:
        result = (
            get_supabase_client()
            .table("project_metrics")
            .select(_METRICS_FIELDS)
            .eq("project_id", project_id)
            .order("period_start", desc=True)
            .execute()
        )
        return result.data or []

    rows = await asyncio.to_thread(_query)
    return [ProjectMetricsResponse(**r) for r in rows]
