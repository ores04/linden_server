import asyncio
import json
import logging
import re
from typing import Any

from openrouter import GEMINI_FLASH_LITE, JSON_FORMAT, router_client

from cs.models import JobGraphResponse, ReactFlowEdge, ReactFlowNode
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

    resolutions = await _ask_for_edge_resolutions(screens, open_edges)
    resolutions_by_edge_id = {
        str(resolution.get("edge_id")): resolution
        for resolution in resolutions
        if resolution.get("edge_id") is not None
    }

    updates: list[dict[str, Any]] = []
    for edge in open_edges:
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

    await _upsert_edge_updates(updates)


async def get_react_flow_graph(job_id: str) -> JobGraphResponse:
    screens = await _fetch_screens(job_id)
    if not screens:
        return JobGraphResponse(nodes=[], edges=[])

    screen_ids = [str(screen["id"]) for screen in screens]
    edges = await _fetch_edges(screen_ids)
    nodes = [_screen_to_node(screen) for screen in screens]
    react_flow_edges: list[ReactFlowEdge] = []

    for edge in edges:
        resolved = bool(edge.get("resolved"))
        target = edge.get("to_screen_id")
        if target is None:
            target = f"open-{edge['id']}"
            nodes.append(_open_destination_node(edge, target))

        react_flow_edges.append(
            ReactFlowEdge(
                id=str(edge["id"]),
                source=str(edge["from_screen_id"]),
                target=str(target),
                label=edge.get("from_element_id") or None,
                data={
                    "from_element_id": edge.get("from_element_id"),
                    "predicted_destination": edge.get("predicted_destination"),
                    "resolved": resolved,
                    "confidence": edge.get("confidence"),
                },
                style={
                    "stroke": "#22c55e" if resolved else "#f97316",
                    "strokeWidth": 2,
                },
                animated=not resolved,
            )
        )

    return JobGraphResponse(nodes=nodes, edges=react_flow_edges)


async def _fetch_screens(job_id: str) -> list[dict[str, Any]]:
    def _query() -> list[dict[str, Any]]:
        response = (
            get_supabase_client()
            .table("cs_screens")
            .select("id,job_id,screen_id,label,screen_type,platform,screenshot_url")
            .eq("job_id", job_id)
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
                "If none are likely, use null for screen_id and a low confidence."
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


async def _upsert_edge_updates(updates: list[dict[str, Any]]) -> None:
    if not updates:
        return

    def _query() -> None:
        get_supabase_client().table("cs_edges").upsert(updates).execute()

    await asyncio.to_thread(_query)


def _screen_to_node(screen: dict[str, Any]) -> ReactFlowNode:
    return ReactFlowNode(
        id=str(screen["id"]),
        data={
            "label": screen.get("label") or screen.get("screen_id") or "Screen",
            "screen_id": screen.get("screen_id"),
            "screen_type": screen.get("screen_type"),
            "platform": screen.get("platform"),
            "screenshot_url": screen.get("screenshot_url"),
        },
    )


def _open_destination_node(edge: dict[str, Any], node_id: str) -> ReactFlowNode:
    return ReactFlowNode(
        id=node_id,
        data={
            "label": edge.get("predicted_destination") or "Open destination",
            "unresolved": True,
        },
        style={
            "border": "1px dashed #f97316",
            "color": "#f97316",
        },
    )
