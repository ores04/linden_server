from typing import Callable, Literal

# ── MET tables ────────────────────────────────────────────────────────────────
# Source: Ainsworth compendium of physical activities (adapted for HR zones)

_RUNNING_ZONE_MET: dict[int, float] = {
    1: 4.0,   # very easy jog / brisk walk
    2: 6.0,   # easy aerobic run
    3: 9.0,   # moderate / tempo
    4: 11.0,  # threshold
    5: 13.0,  # max effort
}

_CYCLING_ZONE_MET: dict[int, float] = {
    1: 4.0,
    2: 6.0,
    3: 8.5,
    4: 10.0,
    5: 12.0,
}

_STRENGTH_INTENSITY_MET: dict[str, float] = {
    "light": 3.5,      # bodyweight / isolation exercises
    "moderate": 5.0,   # compound lifts, normal sets
    "heavy": 6.0,      # powerlifting / HIIT-style
}

_DEFAULT_WEIGHT_KG = 70.0


# ── Callables ─────────────────────────────────────────────────────────────────

def _calculate_running_calories(
    duration_minutes: float,
    zone: int,
    weight_kg: float = _DEFAULT_WEIGHT_KG,
) -> dict:
    met = _RUNNING_ZONE_MET.get(zone, 8.0)
    calories = met * weight_kg * (duration_minutes / 60.0)
    return {
        "calories_burned": round(calories),
        "met_used": met,
        "formula": f"{met} MET × {weight_kg} kg × {duration_minutes / 60:.2f} h",
    }


def _calculate_cycling_calories(
    duration_minutes: float,
    zone: int,
    weight_kg: float = _DEFAULT_WEIGHT_KG,
) -> dict:
    met = _CYCLING_ZONE_MET.get(zone, 7.0)
    calories = met * weight_kg * (duration_minutes / 60.0)
    return {
        "calories_burned": round(calories),
        "met_used": met,
        "formula": f"{met} MET × {weight_kg} kg × {duration_minutes / 60:.2f} h",
    }


def _calculate_strength_training_calories(
    duration_minutes: float,
    intensity: Literal["light", "moderate", "heavy"] = "moderate",
    weight_kg: float = _DEFAULT_WEIGHT_KG,
) -> dict:
    met = _STRENGTH_INTENSITY_MET.get(intensity, 5.0)
    calories = met * weight_kg * (duration_minutes / 60.0)
    return {
        "calories_burned": round(calories),
        "met_used": met,
        "formula": f"{met} MET × {weight_kg} kg × {duration_minutes / 60:.2f} h",
    }


# ── Tool schemas (OpenAI function-calling format) ─────────────────────────────

RUNNING_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "calculate_running_calories",
        "description": (
            "Calculate calories burned during a run given duration, heart rate zone (1–5), "
            "and optionally user weight. Zone 1 = very easy jog, Zone 5 = max effort sprint."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "duration_minutes": {
                    "type": "number",
                    "description": "Duration of the run in minutes.",
                },
                "zone": {
                    "type": "integer",
                    "enum": [1, 2, 3, 4, 5],
                    "description": "Heart rate zone 1 (easiest) to 5 (hardest).",
                },
                "weight_kg": {
                    "type": "number",
                    "description": "User body weight in kilograms. Defaults to 70 kg if unknown.",
                },
            },
            "required": ["duration_minutes", "zone"],
        },
    },
}

CYCLING_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "calculate_cycling_calories",
        "description": (
            "Calculate calories burned during a cycling session given duration, heart rate zone (1–5), "
            "and optionally user weight."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "duration_minutes": {
                    "type": "number",
                    "description": "Duration of the cycling session in minutes.",
                },
                "zone": {
                    "type": "integer",
                    "enum": [1, 2, 3, 4, 5],
                    "description": "Heart rate zone 1 (easiest) to 5 (hardest).",
                },
                "weight_kg": {
                    "type": "number",
                    "description": "User body weight in kilograms. Defaults to 70 kg if unknown.",
                },
            },
            "required": ["duration_minutes", "zone"],
        },
    },
}

STRENGTH_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "calculate_strength_training_calories",
        "description": (
            "Calculate calories burned during a strength training session given duration, "
            "intensity level, and optionally user weight."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "duration_minutes": {
                    "type": "number",
                    "description": "Duration of the session in minutes.",
                },
                "intensity": {
                    "type": "string",
                    "enum": ["light", "moderate", "heavy"],
                    "description": (
                        "Training intensity: 'light' (bodyweight/isolation), "
                        "'moderate' (compound lifts), 'heavy' (powerlifting/HIIT)."
                    ),
                },
                "weight_kg": {
                    "type": "number",
                    "description": "User body weight in kilograms. Defaults to 70 kg if unknown.",
                },
            },
            "required": ["duration_minutes"],
        },
    },
}

ALL_TOOLS: list[dict] = [RUNNING_TOOL, CYCLING_TOOL, STRENGTH_TOOL]

TOOL_REGISTRY: dict[str, Callable[..., dict]] = {
    "calculate_running_calories": _calculate_running_calories,
    "calculate_cycling_calories": _calculate_cycling_calories,
    "calculate_strength_training_calories": _calculate_strength_training_calories,
}
