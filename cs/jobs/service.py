import asyncio
import uuid
from typing import Any

from cs.jobs.models import JobCreateResponse, JobStatusResponse, ScreenshotImage
from cs.projects.service import get_project
from cs.supabase_client import get_supabase_client


async def create_job(
    app_name: str, image_data_list: list[ScreenshotImage], project_id: str
) -> JobCreateResponse:
    job_id = uuid.uuid4()
    row = {
        "id": str(job_id),
        "project_id": project_id,
        "app_name": app_name,
        "status": "pending",
        "screen_count": len(image_data_list),
        "processed_count": 0,
        "error_message": None,
    }

    def _insert() -> None:
        get_supabase_client().table("cs_jobs").insert(row).execute()

    await asyncio.to_thread(_insert)
    return JobCreateResponse(job_id=job_id, status="pending")


async def get_job_status(job_id: str) -> JobStatusResponse | None:
    row = await _fetch_job(job_id)
    if row is None:
        return None
    return _row_to_job_status(row)


async def get_job_status_for_user(job_id: str, user_id: str) -> JobStatusResponse | None:
    row = await _fetch_job(job_id)
    if row is None:
        return None
    project_id = row.get("project_id")
    if project_id is None:
        return None
    if await get_project(user_id=user_id, project_id=str(project_id)) is None:
        return None
    return _row_to_job_status(row)


def _row_to_job_status(row: dict[str, Any]) -> JobStatusResponse:
    return JobStatusResponse(
        job_id=row["id"],
        status=row["status"],
        screen_count=row.get("screen_count") or 0,
        processed_count=row.get("processed_count") or 0,
        error_message=row.get("error_message"),
    )


async def _fetch_job(job_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_jobs")
            .select("id,project_id,status,screen_count,processed_count,error_message")
            .eq("id", job_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _update_job(job_id: str, updates: dict[str, Any]) -> None:
    def _query() -> None:
        get_supabase_client().table("cs_jobs").update(updates).eq("id", job_id).execute()

    await asyncio.to_thread(_query)
