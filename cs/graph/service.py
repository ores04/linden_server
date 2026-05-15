import asyncio
import json
import logging
import re
import uuid
from typing import Any

from cs.openrouter_client import router_client
from openrouter import GEMINI_FLASH_LITE, JSON_FORMAT

from cs.graph.models import (
    EdgeResponse,
    HighlightBbox,
    JobGraphResponse,
    NavigationEdge,
    PotentialEdge,
    ScreenElementPatchResponse,
    ScreenNode,
)
from cs.projects.service import get_project
from cs.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)

MIN_RESOLUTION_CONFIDENCE = 0.7


async def resolve_open_edges(job_id: str) -> None:
    screens = await _fetch_screens(job_id)
    if not screens:
        return

    screen_ids = [str(screen["id"]) for screen in screens]
    open_edges = await _fetch_edges(screen_ids, resolved=False)
    if not open_edges:
        return

    resolvable_edges = [edge for edge in open_edges if _should_attempt_edge_resolution(edge)]
    if not resolvable_edges:
        return

    resolutions = await _ask_for_edge_resolutions(screens, resolvable_edges)
    resolutions_by_edge_id = {
        str(resolution.get("edge_id")): resolution
        for resolution in resolutions
        if resolution.get("edge_id") is not None
    }

    updates: list[dict[str, Any]] = []
    for edge in resolvable_edges:
        edge_id = str(edge["id"])
        resolution = resolutions_by_edge_id.get(edge_id, {})
        confidence = _coerce_confidence(resolution.get("confidence"))
        target_screen_id = _match_screen_id(resolution.get("screen_id"), screens)

        update: dict[str, Any] = {
            "id": edge_id,
            "confidence": confidence,
            "resolved": False,
            "to_screen_id": None,
        }
        if target_screen_id is not None and confidence >= MIN_RESOLUTION_CONFIDENCE:
            update["to_screen_id"] = target_screen_id
            update["resolved"] = True
        updates.append(update)

    await _update_edge_resolutions(updates)


async def get_graph(job_id: str) -> JobGraphResponse:
    screens = await _fetch_screens(job_id)
    if not screens:
        return JobGraphResponse(nodes=[], edges=[], potential_edges=[])

    screen_ids = [str(screen["id"]) for screen in screens]
    edges, element_bboxes = await asyncio.gather(
        _fetch_edges(screen_ids),
        _fetch_element_bboxes(screen_ids),
    )
    nodes = [_screen_to_node(screen) for screen in screens]
    nav_edges: list[NavigationEdge] = []
    potential_edges: list[PotentialEdge] = []

    for edge in edges:
        to_screen_id = edge.get("to_screen_id")
        if to_screen_id is not None and bool(edge.get("resolved")):
            nav_edges.append(
                NavigationEdge(
                    id=str(edge["id"]),
                    from_screen_id=str(edge["from_screen_id"]),
                    to_screen_id=str(to_screen_id),
                    from_element_id=edge.get("from_element_id") or None,
                    hbbox=_edge_hbbox(edge, element_bboxes),
                    via=_edge_label(edge),
                    label=_edge_label(edge),
                    predicted_destination=edge.get("predicted_destination"),
                    confidence=edge.get("confidence"),
                )
            )
        else:
            hbbox = _edge_hbbox(edge, element_bboxes)
            if hbbox is None:
                continue
            potential_edges.append(
                PotentialEdge(
                    id=str(edge["id"]),
                    from_screen_id=str(edge["from_screen_id"]),
                    from_element_id=edge.get("from_element_id") or None,
                    hbbox=hbbox,
                    via=_edge_label(edge),
                    label=_edge_label(edge),
                    predicted_destination=edge.get("predicted_destination"),
                    confidence=edge.get("confidence"),
                )
            )

    return JobGraphResponse(nodes=nodes, edges=nav_edges, potential_edges=potential_edges)


async def _fetch_screens(job_id: str) -> list[dict[str, Any]]:
    def _query() -> list[dict[str, Any]]:
        response = (
            get_supabase_client()
            .table("cs_screens")
            .select("id,job_id,screen_id,label,screen_type,platform,screenshot_url")
            .eq("job_id", job_id)
            .eq("archived", False)
            .execute()
        )
        return response.data or []

    return await asyncio.to_thread(_query)


async def _fetch_edges(
    screen_ids: list[str],
    *,
    resolved: bool | None = None,
) -> list[dict[str, Any]]:
    if not screen_ids:
        return []

    def _query() -> list[dict[str, Any]]:
        query = (
            get_supabase_client()
            .table("cs_edges")
            .select(
                "id,from_screen_id,from_element_id,to_screen_id,predicted_destination,resolved,confidence"
            )
            .in_("from_screen_id", screen_ids)
        )
        if resolved is not None:
            query = query.eq("resolved", resolved)
        response = query.execute()
        return response.data or []

    return await asyncio.to_thread(_query)


async def _fetch_element_bboxes(screen_ids: list[str]) -> dict[tuple[str, str], HighlightBbox]:
    if not screen_ids:
        return {}

    def _query() -> list[dict[str, Any]]:
        response = (
            get_supabase_client()
            .table("cs_elements")
            .select("screen_id,element_id,bbox")
            .in_("screen_id", screen_ids)
            .execute()
        )
        return response.data or []

    rows = await asyncio.to_thread(_query)
    bboxes: dict[tuple[str, str], HighlightBbox] = {}
    for row in rows:
        screen_id = row.get("screen_id")
        element_id = row.get("element_id")
        if screen_id is None or element_id is None:
            continue
        hbbox = _normalize_hbbox(row.get("bbox"))
        if hbbox is not None:
            bboxes[(str(screen_id), str(element_id))] = hbbox
    return bboxes


async def _fetch_job_ids_for_project(project_id: str) -> list[str]:
    def _query() -> list[dict[str, Any]]:
        response = (
            get_supabase_client()
            .table("cs_jobs")
            .select("id")
            .eq("project_id", project_id)
            .execute()
        )
        return response.data or []

    rows = await asyncio.to_thread(_query)
    return [str(row["id"]) for row in rows]


async def get_project_graph(project_id: str, user_id: str) -> JobGraphResponse | None:
    if await get_project(user_id=user_id, project_id=project_id) is None:
        return None

    job_ids = await _fetch_job_ids_for_project(project_id)
    if not job_ids:
        return JobGraphResponse(nodes=[], edges=[], potential_edges=[])

    screen_lists = await asyncio.gather(*[_fetch_screens(job_id) for job_id in job_ids])
    all_screens = [s for screens in screen_lists for s in screens]
    if not all_screens:
        return JobGraphResponse(nodes=[], edges=[], potential_edges=[])

    screen_ids = [str(s["id"]) for s in all_screens]
    edges, element_bboxes = await asyncio.gather(
        _fetch_edges(screen_ids),
        _fetch_element_bboxes(screen_ids),
    )

    nodes = [_screen_to_node(s) for s in all_screens]
    nav_edges: list[NavigationEdge] = []
    potential_edges: list[PotentialEdge] = []
    for edge in edges:
        to_screen_id = edge.get("to_screen_id")
        if to_screen_id is not None and bool(edge.get("resolved")):
            nav_edges.append(NavigationEdge(
                id=str(edge["id"]),
                from_screen_id=str(edge["from_screen_id"]),
                to_screen_id=str(to_screen_id),
                from_element_id=edge.get("from_element_id") or None,
                hbbox=_edge_hbbox(edge, element_bboxes),
                via=_edge_label(edge),
                label=_edge_label(edge),
                predicted_destination=edge.get("predicted_destination"),
                confidence=edge.get("confidence"),
            ))
        else:
            hbbox = _edge_hbbox(edge, element_bboxes)
            if hbbox is None:
                continue
            potential_edges.append(PotentialEdge(
                id=str(edge["id"]),
                from_screen_id=str(edge["from_screen_id"]),
                from_element_id=edge.get("from_element_id") or None,
                hbbox=hbbox,
                via=_edge_label(edge),
                label=_edge_label(edge),
                predicted_destination=edge.get("predicted_destination"),
                confidence=edge.get("confidence"),
            ))

    return JobGraphResponse(nodes=nodes, edges=nav_edges, potential_edges=potential_edges)


async def resolve_edge_to_screen(
    *,
    project_id: str,
    edge_id: str,
    to_screen_id: str,
) -> EdgeResponse | None:
    return await update_edge_destination(
        project_id=project_id,
        edge_id=edge_id,
        to_screen_id=to_screen_id,
    )


async def update_edge_destination(
    *,
    project_id: str,
    edge_id: str,
    to_screen_id: str | None,
) -> EdgeResponse | None:
    if to_screen_id is not None and await _fetch_screen_for_project(project_id, to_screen_id) is None:
        return None
    edge = await _fetch_edge_for_project(project_id, edge_id)
    if edge is None:
        return None

    updates = (
        {"to_screen_id": None, "resolved": False, "confidence": None}
        if to_screen_id is None
        else {
            "to_screen_id": to_screen_id,
            "resolved": True,
            "confidence": edge.get("confidence") or 1.0,
        }
    )
    updated = await _update_project_edge(project_id, edge_id, updates)
    return _edge_to_response(updated) if updated is not None else None


async def update_screen_element(
    *,
    project_id: str,
    screen_id: str,
    element_id: str,
    label: str | None,
    update_label: bool,
    leads_to_screen_id: str | None,
    update_navigation: bool,
) -> ScreenElementPatchResponse | None:
    screen = await _fetch_screen_for_project(project_id, screen_id)
    if screen is None:
        return None

    element = await _fetch_element_for_project(project_id, screen_id, element_id)
    if element is None:
        return None

    target_screen: dict[str, Any] | None = None
    if update_navigation and leads_to_screen_id is not None:
        target_screen = await _fetch_screen_for_project(project_id, leads_to_screen_id)
        if target_screen is None:
            return None

    element_updates: dict[str, Any] = {}
    if update_label:
        element_updates["label"] = label
    if update_navigation:
        element_updates["leads_to_description"] = _screen_display_label(target_screen)

    if element_updates:
        await _update_element(project_id, screen_id, element_id, element_updates)

    affected_edge: EdgeResponse | None = None
    if update_navigation:
        affected_edge = await _upsert_element_edge(
            project_id=project_id,
            screen_id=screen_id,
            element_id=element_id,
            target_screen=target_screen,
        )

    refreshed_screen = await _fetch_screen_for_project(project_id, screen_id)
    return ScreenElementPatchResponse(
        screen=_screen_to_node(refreshed_screen or screen),
        edge=affected_edge,
    )


async def delete_edge(*, project_id: str, edge_id: str) -> bool:
    def _query() -> bool:
        result = (
            get_supabase_client()
            .table("cs_edges")
            .delete()
            .eq("id", edge_id)
            .eq("project_id", project_id)
            .execute()
        )
        return bool(result.data or [])

    return await asyncio.to_thread(_query)


async def resolve_edge_with_new_screen(
    *,
    project_id: str,
    edge_id: str,
    job_id: str,
    image_data: Any,
    label: str | None = None,
    screen_type: str | None = None,
) -> tuple[ScreenNode, EdgeResponse]:
    from cs.processing.service import (
        _build_screen_records,
        _upload_screenshot,
        _upsert_screen_bundle,
    )
    from cs.processing.vision import analyze_screenshot

    edge = await _fetch_edge_for_project(project_id, edge_id)
    if edge is None:
        raise ValueError("edge_not_found")

    screenshot_url = await _upload_screenshot(job_id, image_data)
    analysis = await analyze_screenshot(image_data.data, image_data.content_type)
    screen_row, element_rows, edge_rows = _build_screen_records(
        job_id=job_id,
        project_id=project_id,
        image_data=image_data,
        screenshot_url=screenshot_url,
        analysis=analysis,
    )
    if label is not None:
        screen_row["label"] = label
    if screen_type is not None:
        screen_row["screen_type"] = screen_type

    await _upsert_screen_bundle(screen_row, element_rows, edge_rows)
    resolved_edge = await resolve_edge_to_screen(
        project_id=project_id,
        edge_id=edge_id,
        to_screen_id=str(screen_row["id"]),
    )
    if resolved_edge is None:
        raise ValueError("edge_not_found")

    return _screen_to_node(screen_row), resolved_edge


async def _fetch_edge_for_project(project_id: str, edge_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_edges")
            .select(
                "id,project_id,from_screen_id,from_element_id,to_screen_id,predicted_destination,resolved,confidence"
            )
            .eq("id", edge_id)
            .eq("project_id", project_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _fetch_screen_for_project(project_id: str, screen_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_screens")
            .select("id,project_id,job_id,screen_id,label,screen_type,platform,screenshot_url,archived")
            .eq("id", screen_id)
            .eq("project_id", project_id)
            .eq("archived", False)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _fetch_element_for_project(
    project_id: str,
    screen_id: str,
    element_id: str,
) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_elements")
            .select(
                "id,project_id,screen_id,element_id,type,label,bbox,is_primary,predicted_action,leads_to_description"
            )
            .eq("project_id", project_id)
            .eq("screen_id", screen_id)
            .eq("element_id", element_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _update_element(
    project_id: str,
    screen_id: str,
    element_id: str,
    updates: dict[str, Any],
) -> None:
    def _query() -> None:
        (
            get_supabase_client()
            .table("cs_elements")
            .update(updates)
            .eq("project_id", project_id)
            .eq("screen_id", screen_id)
            .eq("element_id", element_id)
            .execute()
        )

    await asyncio.to_thread(_query)


async def _fetch_edge_for_element(
    project_id: str,
    screen_id: str,
    element_id: str,
) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_edges")
            .select(
                "id,project_id,from_screen_id,from_element_id,to_screen_id,predicted_destination,resolved,confidence"
            )
            .eq("project_id", project_id)
            .eq("from_screen_id", screen_id)
            .eq("from_element_id", element_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _upsert_element_edge(
    *,
    project_id: str,
    screen_id: str,
    element_id: str,
    target_screen: dict[str, Any] | None,
) -> EdgeResponse | None:
    existing = await _fetch_edge_for_element(project_id, screen_id, element_id)
    if target_screen is None:
        if existing is None:
            return None
        updated = await _update_project_edge(
            project_id,
            str(existing["id"]),
            {"to_screen_id": None, "resolved": False, "confidence": None},
        )
        return _edge_to_response(updated) if updated is not None else None

    predicted_destination = _screen_display_label(target_screen)
    updates = {
        "to_screen_id": str(target_screen["id"]),
        "predicted_destination": predicted_destination,
        "resolved": True,
        "confidence": existing.get("confidence") if existing is not None else 1.0,
    }
    if updates["confidence"] is None:
        updates["confidence"] = 1.0

    if existing is not None:
        updated = await _update_project_edge(project_id, str(existing["id"]), updates)
        return _edge_to_response(updated) if updated is not None else None

    edge_row = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "from_screen_id": screen_id,
        "from_element_id": element_id,
        "to_screen_id": str(target_screen["id"]),
        "predicted_destination": predicted_destination,
        "resolved": True,
        "confidence": 1.0,
    }

    def _insert() -> dict[str, Any]:
        response = get_supabase_client().table("cs_edges").insert(edge_row).execute()
        rows = response.data or []
        return rows[0] if rows else edge_row

    return _edge_to_response(await asyncio.to_thread(_insert))


async def _update_project_edge(
    project_id: str,
    edge_id: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            get_supabase_client()
            .table("cs_edges")
            .update(updates)
            .eq("id", edge_id)
            .eq("project_id", project_id)
            .execute()
        )
        rows = response.data or []
        if rows:
            return rows[0]
        return {
            "id": edge_id,
            "from_screen_id": updates.get("from_screen_id"),
            "from_element_id": updates.get("from_element_id"),
            "to_screen_id": updates.get("to_screen_id"),
            "predicted_destination": updates.get("predicted_destination"),
            "resolved": updates.get("resolved", False),
            "confidence": updates.get("confidence"),
        }

    updated = await asyncio.to_thread(_query)
    if updated is not None and updated.get("from_screen_id") is None:
        return await _fetch_edge_for_project(project_id, edge_id)
    return updated


async def _ask_for_edge_resolutions(
    screens: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    payload = {
        "screens": [
            {
                "screen_id": str(screen["id"]),
                "logical_screen_id": screen.get("screen_id"),
                "label": screen.get("label"),
                "screen_type": screen.get("screen_type"),
                "platform": screen.get("platform"),
            }
            for screen in screens
        ],
        "open_edges": [
            {
                "edge_id": str(edge["id"]),
                "from_screen_id": str(edge["from_screen_id"]),
                "from_element_id": edge.get("from_element_id"),
                "predicted_destination": edge.get("predicted_destination"),
            }
            for edge in edges
        ],
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You resolve predicted UI navigation edges to known screens. "
                "Choose the most likely destination screen for each edge from the supplied screens. "
                "If none are likely, use null for screen_id and a low confidence. "
                "Do not resolve refresh/reload/current-screen content update outcomes to the current screen."
            ),
        },
        {
            "role": "user",
            "content": (
                "Given these screens and open edges, return only JSON with a resolutions array. "
                "Each resolution must include edge_id, screen_id, and confidence from 0 to 1. "
                "screen_id must be one of the supplied screen_id values or null.\n\n"
                f"{json.dumps(payload, ensure_ascii=False)}"
            ),
        },
    ]
    raw = await router_client.chat(GEMINI_FLASH_LITE, messages, response_format=JSON_FORMAT)
    return _parse_resolutions(raw)


def _parse_resolutions(raw: str) -> list[dict[str, Any]]:
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
    cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE).strip()
    parsed: Any
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("[")
        end = cleaned.rfind("]")
        if start == -1 or end == -1 or end <= start:
            raise
        parsed = json.loads(cleaned[start:end + 1])

    if isinstance(parsed, dict):
        parsed = parsed.get("resolutions", [])
    if not isinstance(parsed, list):
        raise ValueError("Edge resolution response must be a JSON array.")
    return [item for item in parsed if isinstance(item, dict)]


def _coerce_confidence(value: Any) -> float:
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(confidence, 1.0))


def _should_attempt_edge_resolution(edge: dict[str, Any]) -> bool:
    predicted_destination = edge.get("predicted_destination")
    if predicted_destination is None:
        return False

    destination = str(predicted_destination).strip().lower()
    if not destination:
        return False

    non_screen_prefixes = (
        "refresh",
        "refreshes",
        "reload",
        "reloads",
    )
    if destination.startswith(non_screen_prefixes):
        return False

    current_screen_phrases = (
        "current screen",
        "current page",
        "same screen",
        "same page",
    )
    return not any(phrase in destination for phrase in current_screen_phrases)


def _match_screen_id(value: Any, screens: list[dict[str, Any]]) -> str | None:
    if value is None:
        return None
    needle = str(value)
    for screen in screens:
        if needle == str(screen["id"]):
            return str(screen["id"])
    for screen in screens:
        if needle == str(screen.get("screen_id")):
            return str(screen["id"])
    return None


async def _update_edge_resolutions(updates: list[dict[str, Any]]) -> None:
    if not updates:
        return

    def _query() -> None:
        client = get_supabase_client()
        for update in updates:
            edge_id = update.get("id")
            if edge_id is None:
                continue
            update_values = {key: value for key, value in update.items() if key != "id"}
            client.table("cs_edges").update(update_values).eq("id", edge_id).execute()

    await asyncio.to_thread(_query)


def _screen_to_node(screen: dict[str, Any]) -> ScreenNode:
    return ScreenNode(
        id=str(screen["id"]),
        label=screen.get("label") or screen.get("screen_id") or "Screen",
        screen_id=screen.get("screen_id"),
        screen_type=screen.get("screen_type"),
        platform=screen.get("platform"),
        screenshot_url=screen.get("screenshot_url"),
    )


def _screen_display_label(screen: dict[str, Any] | None) -> str | None:
    if screen is None:
        return None
    label = screen.get("label") or screen.get("screen_id")
    if label is None:
        return None
    cleaned = str(label).strip()
    return cleaned or None


def _edge_to_response(edge: dict[str, Any]) -> EdgeResponse:
    return EdgeResponse(
        id=str(edge["id"]),
        from_screen_id=str(edge["from_screen_id"]),
        to_screen_id=str(edge["to_screen_id"]) if edge.get("to_screen_id") is not None else None,
        from_element_id=edge.get("from_element_id") or None,
        hbbox=_normalize_hbbox(edge.get("hbbox")),
        via=_edge_label(edge),
        label=_edge_label(edge),
        predicted_destination=edge.get("predicted_destination"),
        resolved=bool(edge.get("resolved")),
        confidence=edge.get("confidence"),
    )


def _edge_label(edge: dict[str, Any]) -> str | None:
    destination = edge.get("predicted_destination")
    if destination is None:
        return None
    label = str(destination).strip()
    return label or None


def _edge_hbbox(
    edge: dict[str, Any],
    element_bboxes: dict[tuple[str, str], HighlightBbox],
) -> HighlightBbox | None:
    from_element_id = edge.get("from_element_id")
    if from_element_id is None:
        return None
    return element_bboxes.get((str(edge["from_screen_id"]), str(from_element_id)))


def _normalize_hbbox(value: Any) -> HighlightBbox | None:
    if not isinstance(value, dict):
        return None
    normalized: dict[str, float] = {}
    for key in ("x", "y", "width", "height"):
        if key not in value:
            return None
        try:
            normalized[key] = float(value[key])
        except (TypeError, ValueError):
            return None
    return HighlightBbox(**normalized)
