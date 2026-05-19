import asyncio
import logging
import mimetypes
import time
import uuid
from pathlib import Path
from typing import Any

from log_events import ErrorEvent, emit

from cs.graph.service import resolve_open_edges
from cs.jobs.models import ScreenshotImage
from cs.jobs.service import _fetch_job, _update_job
from cs.metrics import record_screen_indexed
from cs.processing.vision import analyze_screenshot
from cs.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)

SCREENSHOT_BUCKET = "cs-screenshots"
EDGE_ELEMENT_TYPES = {
    "button",
    "card",
    "chip",
    "fab",
    "icon_button",
    "list_item",
    "menu_item",
    "tab",
    "text_link",
    "top_nav_item",
    "bottom_nav_item",
}
EDGE_ACTION_PREFIXES = (
    "create",
    "creates",
    "delete",
    "deletes",
    "display",
    "displays",
    "go",
    "goes",
    "launch",
    "launches",
    "navigate",
    "navigates",
    "open",
    "opens",
    "present",
    "presents",
    "refresh",
    "refreshes",
    "reload",
    "reloads",
    "show",
    "shows",
    "start",
    "starts",
    "submit",
    "submits",
    "update",
    "updates",
    "view",
    "views",
)
EDGE_ACTION_KEYWORDS = (
    "capture",
    "create",
    "delete",
    "detail",
    "external",
    "input",
    "modal",
    "picker",
    "refresh",
    "reload",
    "screen",
    "submit",
    "tab",
    "update",
)
LOCAL_ACTION_PREFIXES = ("select", "scroll", "swipe", "toggle")


async def process_screens(
    job_id: str, image_data_list: list[ScreenshotImage], project_id: str
) -> None:
    processed_count = 0
    job_failed = False
    t_start = time.monotonic()
    try:
        await _update_job(job_id, {"status": "processing", "error_message": None})

        for image_data in image_data_list:
            screenshot_url = await _upload_screenshot(job_id, image_data)
            analysis = await analyze_screenshot(image_data.data, image_data.content_type)
            screen_row, element_rows, edge_rows = _build_screen_records(
                job_id=job_id,
                project_id=project_id,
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
        job_failed = True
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
    finally:
        try:
            await record_screen_indexed(
                project_id=project_id,
                screens_count=processed_count,
                job_failed=job_failed,
                indexing_seconds=time.monotonic() - t_start,
            )
        except Exception:
            logger.exception("Failed to record screen_indexed metric (non-critical)")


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
    project_id: str,
    image_data: ScreenshotImage,
    screenshot_url: str,
    analysis: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    screen_db_id = str(uuid.uuid4())
    screen_id = _string_or_default(
        analysis.get("screen_id") or analysis.get("id"),
        f"screen_{image_data.index + 1}",
    )
    screen_row = {
        "id": screen_db_id,
        "job_id": job_id,
        "project_id": project_id,
        "screen_id": screen_id,
        "label": _string_or_default(analysis.get("label"), screen_id),
        "screen_type": _string_or_default(analysis.get("screen_type"), "other"),
        "platform": _string_or_none(analysis.get("platform")),
        "screenshot_url": screenshot_url,
        "raw_json": analysis,
    }

    element_rows: list[dict[str, Any]] = []
    edge_rows: list[dict[str, Any]] = []
    seen_edges: set[str] = set()
    for index, element in enumerate(_analysis_elements(analysis)):
        element_id = _string_or_default(element.get("element_id"), f"element_{index + 1}")
        leads_to_description = _edge_destination_for_element(element)
        element_rows.append(
            {
                "id": str(uuid.uuid4()),
                "screen_id": screen_db_id,
                "project_id": project_id,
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
            _append_edge_row(
                edge_rows=edge_rows,
                seen_edges=seen_edges,
                screen_db_id=screen_db_id,
                project_id=project_id,
                from_element_id=element_id,
                predicted_destination=leads_to_description,
            )

    for edge in _analysis_potential_edges(analysis):
        predicted_destination = _string_or_none(
            edge.get("potential_edge_description")
            or edge.get("edge_outcome_description")
            or edge.get("predicted_destination")
            or edge.get("description")
        )
        if predicted_destination is None:
            continue
        _append_edge_row(
            edge_rows=edge_rows,
            seen_edges=seen_edges,
            screen_db_id=screen_db_id,
            project_id=project_id,
            from_element_id=_string_or_none(edge.get("from_element_id")),
            predicted_destination=predicted_destination,
        )

    for gesture_edge in _gesture_edges(analysis):
        _append_edge_row(
            edge_rows=edge_rows,
            seen_edges=seen_edges,
            screen_db_id=screen_db_id,
            project_id=project_id,
            from_element_id=gesture_edge["from_element_id"],
            predicted_destination=gesture_edge["predicted_destination"],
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


def _analysis_potential_edges(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    edges = analysis.get("potential_edges")
    if not isinstance(edges, list):
        return []
    return [edge for edge in edges if isinstance(edge, dict)]


def _append_edge_row(
    *,
    edge_rows: list[dict[str, Any]],
    seen_edges: set[str],
    screen_db_id: str,
    project_id: str,
    from_element_id: str | None,
    predicted_destination: str,
) -> None:
    edge_key = _edge_destination_key(predicted_destination)
    if edge_key in seen_edges:
        return
    seen_edges.add(edge_key)
    edge_rows.append(
        {
            "id": str(uuid.uuid4()),
            "from_screen_id": screen_db_id,
            "project_id": project_id,
            "from_element_id": from_element_id,
            "to_screen_id": None,
            "predicted_destination": predicted_destination,
            "resolved": False,
            "confidence": None,
        }
    )


def _edge_destination_key(predicted_destination: str) -> str:
    return " ".join(predicted_destination.strip().lower().split())


def _gesture_edges(analysis: dict[str, Any]) -> list[dict[str, str | None]]:
    gestures = analysis.get("possible_gestures")
    if not isinstance(gestures, list):
        return []

    explicit_screen_gestures: set[str] = set()
    for edge in _analysis_potential_edges(analysis):
        trigger = _string_or_none(edge.get("trigger") or edge.get("gesture_type"))
        if trigger is None:
            continue
        if _string_or_none(edge.get("from_element_id")) is not None:
            continue
        predicted_destination = _string_or_none(
            edge.get("potential_edge_description")
            or edge.get("edge_outcome_description")
            or edge.get("predicted_destination")
            or edge.get("description")
        )
        if predicted_destination is not None:
            explicit_screen_gestures.add(trigger.lower())

    edge_rows: list[dict[str, str | None]] = []
    for gesture in gestures:
        if isinstance(gesture, str):
            gesture_type = gesture.strip().lower()
            if gesture_type in explicit_screen_gestures:
                continue
            if gesture_type == "pull_to_refresh":
                edge_rows.append(
                    {
                        "from_element_id": None,
                        "predicted_destination": "Refreshes current screen",
                    }
                )
            continue
        if not isinstance(gesture, dict):
            continue

        gesture_type = _string_or_none(gesture.get("gesture_type") or gesture.get("trigger"))
        if gesture_type is not None and gesture_type.lower() in explicit_screen_gestures:
            continue
        predicted_destination = _string_or_none(
            gesture.get("potential_edge_description")
            or gesture.get("edge_outcome_description")
            or gesture.get("predicted_result")
            or gesture.get("predicted_destination")
        )
        if predicted_destination is None and gesture_type == "pull_to_refresh":
            predicted_destination = "Refreshes current screen"
        if predicted_destination is None:
            continue
        edge_rows.append(
            {
                "from_element_id": _string_or_none(
                    gesture.get("from_element_id") or gesture.get("target_element_id")
                ),
                "predicted_destination": predicted_destination,
            }
        )
    return edge_rows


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


def _edge_destination_for_element(element: dict[str, Any]) -> str | None:
    explicit_destination = _string_or_none(
        element.get("potential_edge_description")
        or element.get("edge_outcome_description")
        or element.get("leads_to_screen_description")
        or element.get("leads_to_description")
    )
    if explicit_destination:
        return explicit_destination

    element_type = _string_or_none(element.get("type"))
    if element_type not in EDGE_ELEMENT_TYPES:
        return None

    action = _string_or_none(element.get("predicted_action"))
    if action is None:
        return None

    normalized_action = action.strip().lower().replace("-", "_").replace(" ", "_")
    if normalized_action.startswith(LOCAL_ACTION_PREFIXES):
        return None
    if element_type in {"bottom_nav_item", "tab", "top_nav_item"} and _coerce_bool(
        element.get("is_active")
    ):
        return None

    action_words = normalized_action.replace("_", " ")
    starts_like_edge = action_words.startswith(EDGE_ACTION_PREFIXES)
    contains_edge_keyword = any(keyword in action_words for keyword in EDGE_ACTION_KEYWORDS)
    if not starts_like_edge and not contains_edge_keyword:
        return None

    destination = action_words
    for prefix in (
        "goes to ",
        "go to ",
        "navigates to ",
        "navigate to ",
        "opens ",
        "open ",
        "presents ",
        "present ",
        "shows ",
        "show ",
        "views ",
        "view ",
        "displays ",
        "display ",
        "navigates ",
        "navigate ",
    ):
        if destination.startswith(prefix):
            destination = destination[len(prefix):]
            break

    destination = destination.strip()
    if not destination:
        return None
    return destination[:1].upper() + destination[1:]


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
