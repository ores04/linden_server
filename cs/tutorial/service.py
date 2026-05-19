import asyncio
import json
import logging
import math
import re
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

from openrouter import GEMINI_FLASH_LITE, JSON_FORMAT

from cs.metrics import record_question_answered
from cs.openrouter_client import router_client
from cs.processing.vision import analyze_screenshot
from cs.projects.service import get_project
from cs.supabase_client import get_supabase_client
from cs.tutorial.models import TutorialQueryResponse, TutorialScreen, TutorialStep

logger = logging.getLogger(__name__)

MIN_TARGET_CONFIDENCE = 0.35
TOP_CANDIDATE_COUNT = 6

_GERMAN_SYNONYMS = {
    "groesse": {"height", "body", "body size", "koerpergroesse", "körpergröße", "stature"},
    "größe": {"height", "body", "body size", "koerpergroesse", "körpergröße", "stature"},
    "gewicht": {"weight", "bodyweight", "body weight", "kg"},
    "profil": {"profile", "account", "settings"},
    "einstellungen": {"settings", "preferences", "profile"},
    "aendern": {"change", "edit", "update", "modify"},
    "ändern": {"change", "edit", "update", "modify"},
    "bearbeiten": {"edit", "change", "update", "modify"},
    "wasser": {"water", "hydration", "drink"},
    "kalorien": {"calories", "kcal", "energy"},
}


@dataclass(frozen=True)
class _Screen:
    id: str
    label: str
    screen_id: str | None
    screen_type: str | None
    screenshot_url: str | None
    raw_json: dict[str, Any]


@dataclass(frozen=True)
class _Element:
    id: str
    screen_id: str
    element_id: str
    type: str | None
    label: str | None
    bbox: dict[str, float] | None
    is_primary: bool
    predicted_action: str | None
    leads_to_description: str | None


@dataclass(frozen=True)
class _Edge:
    id: str
    from_screen_id: str
    from_element_id: str | None
    to_screen_id: str | None
    predicted_destination: str | None
    resolved: bool
    confidence: float | None


@dataclass
class _GraphContext:
    screens: dict[str, _Screen]
    elements_by_screen: dict[str, list[_Element]]
    elements_by_key: dict[tuple[str, str], _Element]
    edges: list[_Edge]


@dataclass(frozen=True)
class _RankedScreen:
    screen: _Screen
    score: float
    reason: str
    doc: str


@dataclass(frozen=True)
class _TargetChoice:
    screen: _Screen | None
    confidence: float
    reason: str | None
    needs_clarification: bool


async def generate_tutorial_query(
    *,
    project_id: str,
    user_id: str,
    text: str,
    current_screen_id: str | None = None,
    screenshot_data: bytes | None = None,
    screenshot_content_type: str | None = None,
    locale: str = "de",
) -> TutorialQueryResponse | None:
    if await get_project(user_id=user_id, project_id=project_id) is None:
        return None

    t_start = time.monotonic()
    total_cost_cents = 0
    query = text.strip()
    context = await _fetch_graph_context(project_id)
    if not context.screens:
        return TutorialQueryResponse(
            answer_text=_no_target_answer(locale),
            needs_clarification=True,
            confidence=0.0,
            match_reason="The project has no indexed screens.",
        )

    target, rerank_cost = await _select_target_screen(query, context, locale)
    total_cost_cents += rerank_cost

    if target.screen is None:
        duration_ms = int((time.monotonic() - t_start) * 1000)
        questions_this_period = await _record_question_metric(project_id, duration_ms, total_cost_cents)
        return TutorialQueryResponse(
            answer_text=_no_target_answer(locale),
            needs_clarification=True,
            confidence=target.confidence,
            match_reason=target.reason,
            questions_this_period=questions_this_period,
        )

    start_screen = await _resolve_start_screen(
        context=context,
        target_screen=target.screen,
        current_screen_id=current_screen_id,
        screenshot_data=screenshot_data,
        screenshot_content_type=screenshot_content_type,
    )

    path = _find_path(context, start_screen.id, target.screen.id)
    no_path = start_screen.id != target.screen.id and path is None
    steps = _build_steps(
        context=context,
        start_screen=start_screen,
        target_screen=target.screen,
        path=path or [],
        locale=locale,
        no_path=no_path,
    )
    steps, rewrite_cost = await _rewrite_step_instructions(steps, query=query, locale=locale)
    total_cost_cents += rewrite_cost

    duration_ms = int((time.monotonic() - t_start) * 1000)
    questions_this_period = await _record_question_metric(project_id, duration_ms, total_cost_cents)

    needs_clarification = target.needs_clarification or no_path
    return TutorialQueryResponse(
        answer_text=_answer_text(
            target_screen=target.screen,
            locale=locale,
            no_path=no_path,
            low_confidence=target.confidence < MIN_TARGET_CONFIDENCE,
        ),
        needs_clarification=needs_clarification,
        confidence=target.confidence,
        start_screen=_screen_model(start_screen),
        target_screen=_screen_model(target.screen),
        steps=steps,
        match_reason=target.reason,
        questions_this_period=questions_this_period,
    )


async def _record_question_metric(project_id: str, duration_ms: int, cost_cents: int) -> int | None:
    try:
        return await record_question_answered(
            project_id=project_id,
            duration_ms=duration_ms,
            cost_cents=cost_cents,
        )
    except Exception:
        logger.exception("Failed to record question_answered metric (non-critical)")
        return None


async def _fetch_graph_context(project_id: str) -> _GraphContext:
    def _query() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        client = get_supabase_client()
        screens_response = (
            client.table("cs_screens")
            .select("id,screen_id,label,screen_type,screenshot_url,raw_json")
            .eq("project_id", project_id)
            .eq("archived", False)
            .execute()
        )
        elements_response = (
            client.table("cs_elements")
            .select(
                "id,screen_id,element_id,type,label,bbox,is_primary,predicted_action,leads_to_description"
            )
            .eq("project_id", project_id)
            .execute()
        )
        edges_response = (
            client.table("cs_edges")
            .select(
                "id,from_screen_id,from_element_id,to_screen_id,predicted_destination,resolved,confidence"
            )
            .eq("project_id", project_id)
            .execute()
        )
        return (
            screens_response.data or [],
            elements_response.data or [],
            edges_response.data or [],
        )

    screen_rows, element_rows, edge_rows = await asyncio.to_thread(_query)
    screens = {
        str(row["id"]): _Screen(
            id=str(row["id"]),
            label=_clean(row.get("label") or row.get("screen_id") or "Screen") or "Screen",
            screen_id=_clean(row.get("screen_id")),
            screen_type=_clean(row.get("screen_type")),
            screenshot_url=_clean(row.get("screenshot_url")),
            raw_json=row.get("raw_json") if isinstance(row.get("raw_json"), dict) else {},
        )
        for row in screen_rows
    }

    elements_by_screen: dict[str, list[_Element]] = {}
    elements_by_key: dict[tuple[str, str], _Element] = {}
    for row in element_rows:
        screen_id = str(row["screen_id"])
        element_id = _clean(row.get("element_id"))
        if screen_id not in screens or element_id is None:
            continue
        element = _Element(
            id=str(row["id"]),
            screen_id=screen_id,
            element_id=element_id,
            type=_clean(row.get("type")),
            label=_clean(row.get("label")),
            bbox=_normalize_bbox(row.get("bbox")),
            is_primary=bool(row.get("is_primary")),
            predicted_action=_clean(row.get("predicted_action")),
            leads_to_description=_clean(row.get("leads_to_description")),
        )
        elements_by_screen.setdefault(screen_id, []).append(element)
        elements_by_key[(screen_id, element_id)] = element

    edges = [
        _Edge(
            id=str(row["id"]),
            from_screen_id=str(row["from_screen_id"]),
            from_element_id=_clean(row.get("from_element_id")),
            to_screen_id=str(row["to_screen_id"]) if row.get("to_screen_id") is not None else None,
            predicted_destination=_clean(row.get("predicted_destination")),
            resolved=bool(row.get("resolved")),
            confidence=_coerce_float(row.get("confidence")),
        )
        for row in edge_rows
        if str(row.get("from_screen_id")) in screens
    ]
    return _GraphContext(
        screens=screens,
        elements_by_screen=elements_by_screen,
        elements_by_key=elements_by_key,
        edges=edges,
    )


async def _select_target_screen(
    query: str,
    context: _GraphContext,
    locale: str,
) -> tuple[_TargetChoice, int]:
    ranked = await _rank_screens(query, context)
    if not ranked:
        return _TargetChoice(None, 0.0, "No candidate screens were available.", True), 0

    top = ranked[:TOP_CANDIDATE_COUNT]
    llm_choice, cost_cents = await _llm_rerank_target(query=query, candidates=top, locale=locale)
    if llm_choice is not None:
        screen_id = _match_screen_id(llm_choice.get("screen_id"), context.screens)
        if screen_id is not None:
            confidence = _clamp_confidence(llm_choice.get("confidence"))
            return _TargetChoice(
                context.screens[screen_id],
                confidence,
                _clean(llm_choice.get("reason")) or top[0].reason,
                bool(llm_choice.get("needs_clarification")) or confidence < MIN_TARGET_CONFIDENCE,
            ), cost_cents

    best = top[0]
    if best.score <= 0.0:
        return _TargetChoice(None, 0.0, "No candidate screen matched the question.", True), cost_cents
    return _TargetChoice(
        best.screen,
        best.score,
        best.reason,
        best.score < MIN_TARGET_CONFIDENCE,
    ), cost_cents


async def _rank_screens(query: str, context: _GraphContext) -> list[_RankedScreen]:
    docs = {screen_id: _screen_doc(screen, context) for screen_id, screen in context.screens.items()}
    lexical = {screen_id: _lexical_score(query, doc) for screen_id, doc in docs.items()}
    embedding = await _embedding_scores(query, docs)

    max_lexical = max(lexical.values() or [0.0])
    ranked: list[_RankedScreen] = []
    for screen_id, screen in context.screens.items():
        lexical_score = lexical.get(screen_id, 0.0)
        lexical_norm = lexical_score / max_lexical if max_lexical > 0 else 0.0
        embedding_score = embedding.get(screen_id)
        if embedding_score is None:
            combined = lexical_norm
        else:
            combined = 0.55 * lexical_norm + 0.45 * embedding_score
        ranked.append(
            _RankedScreen(
                screen=screen,
                score=max(0.0, min(combined, 1.0)),
                reason=_rank_reason(query, docs[screen_id], lexical_score, embedding_score),
                doc=docs[screen_id],
            )
        )
    return sorted(ranked, key=lambda item: item.score, reverse=True)


async def _embedding_scores(query: str, docs: dict[str, str]) -> dict[str, float]:
    if not docs:
        return {}
    try:
        embeddings = await router_client.embed([query, *docs.values()])
    except Exception:
        return {}
    if len(embeddings) != len(docs) + 1:
        return {}

    query_embedding = embeddings[0]
    similarities = [
        (screen_id, _cosine_similarity(query_embedding, doc_embedding))
        for screen_id, doc_embedding in zip(docs.keys(), embeddings[1:])
    ]
    if not similarities:
        return {}

    min_sim = min(score for _, score in similarities)
    max_sim = max(score for _, score in similarities)
    if math.isclose(min_sim, max_sim):
        return {screen_id: 0.5 for screen_id, _ in similarities}
    return {
        screen_id: (score - min_sim) / (max_sim - min_sim)
        for screen_id, score in similarities
    }


async def _llm_rerank_target(
    *,
    query: str,
    candidates: list[_RankedScreen],
    locale: str,
) -> tuple[dict[str, Any] | None, int]:
    payload = {
        "locale": locale,
        "user_question": query,
        "candidates": [
            {
                "screen_id": candidate.screen.id,
                "logical_screen_id": candidate.screen.screen_id,
                "label": candidate.screen.label,
                "screen_type": candidate.screen.screen_type,
                "score": round(candidate.score, 3),
                "context": candidate.doc[:1000],
            }
            for candidate in candidates
        ],
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You choose the best app screen for a customer support tutorial. "
                "Return only JSON with screen_id, confidence, reason, and needs_clarification. "
                "screen_id must be one of the supplied candidate screen_id values or null."
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    try:
        raw, cost_cents = await router_client.chat_with_cost(GEMINI_FLASH_LITE, messages, response_format=JSON_FORMAT)
        parsed = _parse_json_object(raw)
    except Exception:
        return None, 0
    return (parsed if isinstance(parsed, dict) else None), cost_cents


async def _resolve_start_screen(
    *,
    context: _GraphContext,
    target_screen: _Screen,
    current_screen_id: str | None,
    screenshot_data: bytes | None,
    screenshot_content_type: str | None,
) -> _Screen:
    current_screen_id = _clean(current_screen_id)
    if current_screen_id is not None:
        matched_id = _match_screen_id(current_screen_id, context.screens)
        if matched_id is not None:
            return context.screens[matched_id]

    if screenshot_data is not None and screenshot_content_type is not None:
        try:
            analysis = await analyze_screenshot(screenshot_data, screenshot_content_type)
            doc = _analysis_doc(analysis)
            ranked = await _rank_screens(doc, context)
            if ranked and ranked[0].score >= 0.25:
                return ranked[0].screen
        except Exception:
            pass

    return target_screen


def _find_path(context: _GraphContext, start_screen_id: str, target_screen_id: str) -> list[_Edge] | None:
    if start_screen_id == target_screen_id:
        return []

    adjacency: dict[str, list[_Edge]] = {}
    for edge in context.edges:
        if edge.resolved and edge.to_screen_id is not None and edge.to_screen_id in context.screens:
            adjacency.setdefault(edge.from_screen_id, []).append(edge)

    queue: deque[tuple[str, list[_Edge]]] = deque([(start_screen_id, [])])
    visited = {start_screen_id}
    while queue:
        screen_id, path = queue.popleft()
        for edge in adjacency.get(screen_id, []):
            next_screen_id = edge.to_screen_id
            if next_screen_id is None or next_screen_id in visited:
                continue
            next_path = [*path, edge]
            if next_screen_id == target_screen_id:
                return next_path
            visited.add(next_screen_id)
            queue.append((next_screen_id, next_path))
    return None


def _build_steps(
    *,
    context: _GraphContext,
    start_screen: _Screen,
    target_screen: _Screen,
    path: list[_Edge],
    locale: str,
    no_path: bool,
) -> list[TutorialStep]:
    if no_path:
        primary = _primary_element(context, target_screen.id)
        return [
            TutorialStep(
                screen_id=target_screen.id,
                screen_label=target_screen.label,
                screenshot_url=target_screen.screenshot_url,
                instruction=_target_instruction(target_screen, locale),
                action_element_id=primary.element_id if primary is not None else None,
                action_label=primary.label if primary is not None else None,
                bbox=primary.bbox if primary is not None else None,
            )
        ]

    if not path:
        primary = _primary_element(context, start_screen.id)
        return [
            TutorialStep(
                screen_id=start_screen.id,
                screen_label=start_screen.label,
                screenshot_url=start_screen.screenshot_url,
                instruction=_already_there_instruction(locale),
                action_element_id=primary.element_id if primary is not None else None,
                action_label=primary.label if primary is not None else None,
                bbox=primary.bbox if primary is not None else None,
            )
        ]

    steps: list[TutorialStep] = []
    for edge in path:
        source = context.screens[edge.from_screen_id]
        element = (
            context.elements_by_key.get((edge.from_screen_id, edge.from_element_id))
            if edge.from_element_id is not None
            else None
        )
        action_label = _action_label(edge, element)
        bbox = (element.bbox if element is not None else None) or _raw_json_bbox(source, edge.from_element_id)
        steps.append(
            TutorialStep(
                screen_id=source.id,
                screen_label=source.label,
                screenshot_url=source.screenshot_url,
                instruction=_tap_instruction(action_label, locale),
                action_element_id=edge.from_element_id,
                action_label=action_label,
                bbox=bbox,
                edge_id=edge.id,
            )
        )

    steps.append(
        TutorialStep(
            screen_id=target_screen.id,
            screen_label=target_screen.label,
            screenshot_url=target_screen.screenshot_url,
            instruction=_target_instruction(target_screen, locale),
        )
    )
    return steps


async def _rewrite_step_instructions(
    steps: list[TutorialStep],
    *,
    query: str,
    locale: str,
) -> tuple[list[TutorialStep], int]:
    if not steps:
        return steps, 0
    payload = {
        "locale": locale,
        "user_question": query,
        "steps": [
            {
                "index": index,
                "screen_label": step.screen_label,
                "action_label": step.action_label,
                "fallback_instruction": step.instruction,
            }
            for index, step in enumerate(steps)
        ],
    }
    messages = [
        {
            "role": "system",
            "content": (
                "Rewrite app tutorial step captions. Keep each instruction short, direct, "
                "and localized. Return only JSON with an instructions array containing "
                "index and instruction."
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    try:
        raw, cost_cents = await router_client.chat_with_cost(GEMINI_FLASH_LITE, messages, response_format=JSON_FORMAT)
        parsed = _parse_json_object(raw)
    except Exception:
        return steps, 0
    instructions = parsed.get("instructions") if isinstance(parsed, dict) else None
    if not isinstance(instructions, list):
        return steps, cost_cents

    by_index: dict[int, str] = {}
    for item in instructions:
        if not isinstance(item, dict):
            continue
        index = item.get("index")
        instruction = _clean(item.get("instruction"))
        if isinstance(index, int) and instruction:
            by_index[index] = instruction

    return [
        step.model_copy(update={"instruction": by_index.get(index, step.instruction)})
        for index, step in enumerate(steps)
    ], cost_cents


def _screen_doc(screen: _Screen, context: _GraphContext | None) -> str:
    parts = [screen.label, screen.screen_id, screen.screen_type]
    raw_elements = screen.raw_json.get("elements")
    if isinstance(raw_elements, list):
        for item in raw_elements:
            if isinstance(item, dict):
                parts.extend([
                    _clean(item.get("label")),
                    _clean(item.get("predicted_action")),
                    _clean(item.get("type")),
                ])

    if context is not None:
        for element in context.elements_by_screen.get(screen.id, []):
            parts.extend([
                element.label,
                element.type,
                element.predicted_action,
                element.leads_to_description,
            ])
        for edge in context.edges:
            if edge.to_screen_id == screen.id or edge.from_screen_id == screen.id:
                parts.append(edge.predicted_destination)
    return " ".join(part for part in parts if part)


def _analysis_doc(analysis: dict[str, Any]) -> str:
    parts = [
        _clean(analysis.get("screen_id") or analysis.get("id")),
        _clean(analysis.get("label")),
        _clean(analysis.get("screen_type")),
    ]
    elements = analysis.get("elements")
    if isinstance(elements, list):
        for element in elements:
            if isinstance(element, dict):
                parts.extend([
                    _clean(element.get("element_id")),
                    _clean(element.get("label")),
                    _clean(element.get("type")),
                    _clean(element.get("predicted_action")),
                    _clean(element.get("leads_to_description")),
                    _clean(element.get("potential_edge_description")),
                ])
    return " ".join(part for part in parts if part)


def _lexical_score(query: str, doc: str) -> float:
    query_terms = _expanded_terms(query)
    doc_normalized = _normalize_text(doc)
    doc_terms = set(doc_normalized.split())
    score = 0.0
    for term in query_terms:
        normalized = _normalize_text(term)
        if not normalized:
            continue
        if normalized in doc_terms:
            score += 1.0
        elif normalized in doc_normalized:
            score += 0.7
    return score


def _expanded_terms(text: str) -> set[str]:
    terms = set(_normalize_text(text).split())
    expanded = set(terms)
    for term in terms:
        expanded.update(_GERMAN_SYNONYMS.get(term, set()))
    return expanded


def _rank_reason(query: str, doc: str, lexical_score: float, embedding_score: float | None) -> str:
    matched = sorted(
        term
        for term in _expanded_terms(query)
        if _normalize_text(term) and _normalize_text(term) in _normalize_text(doc)
    )
    parts = []
    if matched:
        parts.append("Matched terms: " + ", ".join(matched[:6]))
    if lexical_score > 0:
        parts.append(f"lexical={lexical_score:.2f}")
    if embedding_score is not None:
        parts.append(f"semantic={embedding_score:.2f}")
    return "; ".join(parts) or "Best available graph candidate."


def _match_screen_id(value: Any, screens: dict[str, _Screen]) -> str | None:
    if value is None:
        return None
    needle = str(value).strip()
    if needle in screens:
        return needle
    for screen in screens.values():
        if needle == screen.screen_id:
            return screen.id
    return None


def _screen_model(screen: _Screen) -> TutorialScreen:
    return TutorialScreen(
        id=screen.id,
        label=screen.label,
        screen_id=screen.screen_id,
        screen_type=screen.screen_type,
        screenshot_url=screen.screenshot_url,
    )


def _primary_element(context: _GraphContext, screen_id: str) -> _Element | None:
    elements = context.elements_by_screen.get(screen_id, [])
    for el in elements:
        if el.is_primary:
            return el
    return None


def _raw_json_bbox(screen: _Screen, element_id: str | None) -> dict[str, float] | None:
    if element_id is None:
        return None
    raw_elements = screen.raw_json.get("elements")
    if not isinstance(raw_elements, list):
        return None
    for item in raw_elements:
        if isinstance(item, dict) and item.get("element_id") == element_id:
            return _normalize_bbox(item.get("bbox"))
    return None


def _action_label(edge: _Edge, element: _Element | None) -> str:
    return (
        (element.label if element is not None else None)
        or edge.predicted_destination
        or (element.predicted_action if element is not None else None)
        or "weiter"
    )


def _answer_text(
    *,
    target_screen: _Screen,
    locale: str,
    no_path: bool,
    low_confidence: bool,
) -> str:
    if locale.lower().startswith("de"):
        if no_path:
            return f"Ich habe den passenden Bildschirm gefunden: {target_screen.label}. Einen sicheren Pfad dorthin kenne ich noch nicht."
        if low_confidence:
            return f"Ich glaube, du findest es unter {target_screen.label}."
        return f"So gelangst du zu {target_screen.label}."
    if no_path:
        return f"I found the likely screen: {target_screen.label}, but I do not know a safe path to it yet."
    if low_confidence:
        return f"I think this is under {target_screen.label}."
    return f"Here is how to get to {target_screen.label}."


def _no_target_answer(locale: str) -> str:
    if locale.lower().startswith("de"):
        return "Ich konnte keinen passenden Bildschirm im App-Graphen finden."
    return "I could not find a matching screen in the app graph."


def _tap_instruction(action_label: str, locale: str) -> str:
    if locale.lower().startswith("de"):
        return f"Tippe auf {action_label}."
    return f"Tap {action_label}."


def _target_instruction(target_screen: _Screen, locale: str) -> str:
    if locale.lower().startswith("de"):
        return f"Auf {target_screen.label} kannst du die gewünschte Aktion ausführen."
    return f"On {target_screen.label}, you can complete the requested action."


def _already_there_instruction(locale: str) -> str:
    if locale.lower().startswith("de"):
        return "Du bist schon auf dem richtigen Bildschirm."
    return "You are already on the right screen."


def _parse_json_object(raw: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.MULTILINE)
    cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        parsed = json.loads(cleaned[start:end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object.")
    return parsed


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    return dot / (norm_a * norm_b + 1e-9)


def _normalize_text(value: str) -> str:
    text = value.lower()
    text = (
        text.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _normalize_bbox(value: Any) -> dict[str, float] | None:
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
    return normalized


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _coerce_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clamp_confidence(value: Any) -> float:
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(confidence, 1.0))
