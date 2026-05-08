import asyncio
import logging
import mimetypes
import uuid
from pathlib import Path
from typing import Any

from log_events import ErrorEvent, emit

from cs.graph import get_react_flow_graph, resolve_open_edges
from cs.models import JobCreateResponse, JobGraphResponse, JobStatusResponse, ScreenshotImage
from cs.supabase_client import get_supabase_client
from cs.vision import analyze_screenshot

logger = logging.getLogger(__name__)

SCREENSHOT_BUCKET = "cs-screenshots"


async def create_job(app_name: str, image_data_list: list[ScreenshotImage]) -> JobCreateResponse:
    job_id = uuid.uuid4()
    row = {
        "id": str(job_id),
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
    return JobStatusResponse(
        job_id=row["id"],
        status=row["status"],
        screen_count=row.get("screen_count") or 0,
        processed_count=row.get("processed_count") or 0,
        error_message=row.get("error_message"),
    )


async def get_job_graph(job_id: str) -> JobGraphResponse | None:
    if await _fetch_job(job_id) is None:
        return None
    return await get_react_flow_graph(job_id)


async def process_screens(job_id: str, image_data_list: list[ScreenshotImage]) -> None:
    processed_count = 0
    try:
        await _update_job(job_id, {"status": "processing", "error_message": None})

        for image_data in image_data_list:
            screenshot_url = await _upload_screenshot(job_id, image_data)
            analysis = await analyze_screenshot(image_data.data, image_data.content_type)
            screen_row, element_rows, edge_rows = _build_screen_records(
                job_id=job_id,
                image_data=image_data,
                screenshot_url=screenshot_url,
                analysis=analysis,
            )
            await _upsert_screen_bundle(screen_row, element_rows, edge_rows)
            processed_count += 1
            await _update_job(job_id, {"processed_count": processed_count})

        await resolve_open_edges(job_id)
        await _update_job(job_id, {"status": "complete", "processed_count": processed_count})
    except Exception as exc:
        logger.exception("CS screenshot job failed", extra={"job_id": job_id})
        emit(ErrorEvent(state="cs_process_screens", detail=str(exc)))
        try:
            await _update_job(
                job_id,
                {
                    "status": "failed",
                    "processed_count": processed_count,
                    "error_message": str(exc),
                },
            )
        except Exception:
            logger.exception("Failed to mark CS screenshot job as failed", extra={"job_id": job_id})


async def _fetch_job(job_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_jobs")
            .select("id,status,screen_count,processed_count,error_message")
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


async def _upload_screenshot(job_id: str, image_data: ScreenshotImage) -> str:
    extension = _extension_for_image(image_data)
    storage_path = f"{job_id}/{image_data.index + 1}-{uuid.uuid4()}{extension}"

    def _upload() -> Any:
        bucket = get_supabase_client().storage.from_(SCREENSHOT_BUCKET)
        bucket.upload(
            path=storage_path,
            file=image_data.data,
            file_options={
                "content-type": image_data.content_type,
                "upsert": "true",
            },
        )
        return bucket.get_public_url(storage_path)

    public_url = await asyncio.to_thread(_upload)
    return _public_url_to_string(public_url)


def _build_screen_records(
    *,
    job_id: str,
    image_data: ScreenshotImage,
    screenshot_url: str,
    analysis: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    screen_db_id = str(uuid.uuid4())
    screen_id = _string_or_default(analysis.get("screen_id"), f"screen_{image_data.index + 1}")
    screen_row = {
        "id": screen_db_id,
        "job_id": job_id,
        "screen_id": screen_id,
        "label": _string_or_default(analysis.get("label"), screen_id),
        "screen_type": _string_or_default(analysis.get("screen_type"), "other"),
        "platform": _string_or_none(analysis.get("platform")),
        "screenshot_url": screenshot_url,
        "raw_json": analysis,
    }

    element_rows: list[dict[str, Any]] = []
    edge_rows: list[dict[str, Any]] = []
    for index, element in enumerate(_analysis_elements(analysis)):
        element_id = _string_or_default(element.get("element_id"), f"element_{index + 1}")
        leads_to_description = _string_or_none(
            element.get("leads_to_screen_description") or element.get("leads_to_description")
        )
        element_rows.append(
            {
                "id": str(uuid.uuid4()),
                "screen_id": screen_db_id,
                "element_id": element_id,
                "type": _string_or_default(element.get("type"), "other"),
                "label": _string_or_none(element.get("label")),
                "bbox": _normalize_bbox(element),
                "is_primary": _coerce_bool(element.get("is_primary")),
                "predicted_action": _string_or_none(element.get("predicted_action")),
                "leads_to_description": leads_to_description,
            }
        )
        if leads_to_description:
            edge_rows.append(
                {
                    "id": str(uuid.uuid4()),
                    "from_screen_id": screen_db_id,
                    "from_element_id": element_id,
                    "to_screen_id": None,
                    "predicted_destination": leads_to_description,
                    "resolved": False,
                    "confidence": None,
                }
            )

    return screen_row, element_rows, edge_rows


async def _upsert_screen_bundle(
    screen_row: dict[str, Any],
    element_rows: list[dict[str, Any]],
    edge_rows: list[dict[str, Any]],
) -> None:
    def _query() -> None:
        client = get_supabase_client()
        client.table("cs_screens").upsert(screen_row).execute()
        if element_rows:
            client.table("cs_elements").upsert(element_rows).execute()
        if edge_rows:
            client.table("cs_edges").upsert(edge_rows).execute()

    await asyncio.to_thread(_query)


def _analysis_elements(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    elements = analysis.get("elements")
    if not isinstance(elements, list):
        return []
    return [element for element in elements if isinstance(element, dict)]


def _normalize_bbox(element: dict[str, Any]) -> dict[str, float] | None:
    bbox = element.get("bbox") or element.get("bounds") or element.get("bounding_box")
    if not isinstance(bbox, dict):
        return None

    normalized: dict[str, float] = {}
    for key in ("x", "y", "width", "height"):
        value = bbox.get(key)
        if value is None:
            return None
        try:
            normalized[key] = float(value)
        except (TypeError, ValueError):
            return None
    return normalized


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return bool(value)


def _string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _string_or_default(value: Any, default: str) -> str:
    return _string_or_none(value) or default


def _extension_for_image(image_data: ScreenshotImage) -> str:
    if image_data.filename:
        suffix = Path(image_data.filename).suffix.lower()
        if suffix in {".gif", ".jpeg", ".jpg", ".png", ".webp"}:
            return suffix
    return mimetypes.guess_extension(image_data.content_type) or ".png"


def _public_url_to_string(public_url: Any) -> str:
    if isinstance(public_url, str):
        return public_url
    if isinstance(public_url, dict):
        for key in ("publicUrl", "public_url", "signedURL", "signed_url"):
            value = public_url.get(key)
            if isinstance(value, str):
                return value
    data = getattr(public_url, "data", None)
    if isinstance(data, dict):
        for key in ("publicUrl", "public_url", "signedURL", "signed_url"):
            value = data.get(key)
            if isinstance(value, str):
                return value
    return str(public_url)
