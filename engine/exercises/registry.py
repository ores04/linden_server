from __future__ import annotations

import re

from engine.exercises.models import ExerciseBaseModel

EXERCISE_REGISTRY: dict[str, ExerciseBaseModel] = {}
_ALIAS_INDEX: dict[str, str] = {}  # normalised alias → exercise_id, internal


def register(exercise: ExerciseBaseModel) -> None:
    """Add an exercise to the registry and index all its aliases."""
    if exercise.exercise_id in EXERCISE_REGISTRY:
        raise ValueError(f"Exercise '{exercise.exercise_id}' is already registered.")
    EXERCISE_REGISTRY[exercise.exercise_id] = exercise
    for alias in [exercise.display_name, exercise.exercise_id, *exercise.aliases]:
        _ALIAS_INDEX[_normalise_exercise_name(alias)] = exercise.exercise_id


def lookup(exercise_id: str) -> ExerciseBaseModel | None:
    """Direct lookup by exercise_id. Returns None if not found."""
    return EXERCISE_REGISTRY.get(exercise_id)


def fuzzy_match(name: str) -> ExerciseBaseModel | None:
    """Match free-text exercise name to a registered exercise.

    Strategy (in order):
    1. Exact match on exercise_id (case-insensitive)
    2. Exact match on any alias (case-insensitive)
    3. Any registered alias is a substring of name, or name is a
       substring of any alias (case-insensitive)

    Returns first match found or None. Pure string matching only.
    """
    lowered = _normalise_exercise_name(name)

    # 1. Exact match on exercise_id
    for exercise_id, exercise in EXERCISE_REGISTRY.items():
        if _normalise_exercise_name(exercise_id) == lowered:
            return exercise

    # 2. Exact match on any alias
    if lowered in _ALIAS_INDEX:
        return EXERCISE_REGISTRY.get(_ALIAS_INDEX[lowered])

    # 3. Substring match: alias in name, or name in alias
    for alias_lower, exercise_id in _ALIAS_INDEX.items():
        if alias_lower in lowered or lowered in alias_lower:
            return EXERCISE_REGISTRY.get(exercise_id)

    return None


def all_exercises() -> list[ExerciseBaseModel]:
    """Return all registered exercises sorted by exercise_id."""
    return sorted(EXERCISE_REGISTRY.values(), key=lambda e: e.exercise_id)


def _normalise_exercise_name(name: str) -> str:
    lowered = name.lower().replace("&", " and ")
    lowered = lowered.replace("'", "")
    lowered = re.sub(r"[^a-z0-9]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()
