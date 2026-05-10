from __future__ import annotations


def estimate_1rm(
    weight_kg: float,
    reps: int,
    rpe: float | None = None,
) -> float:
    """Estimate one-rep max using the Epley formula.

    Base: weight_kg × (1 + reps / 30)
    If rpe is provided, apply an RPE adjustment:
        rpe_adjustment = (10 - rpe) × 0.03
        result = epley_result × (1 + rpe_adjustment)
    Returns at minimum weight_kg (cannot estimate below the lifted weight).
    """
    epley = weight_kg * (1 + reps / 30)
    if rpe is not None:
        rpe_adjustment = (10 - rpe) * 0.03
        epley = epley * (1 + rpe_adjustment)
    return max(weight_kg, epley)


def intensity_modifier(relative_intensity: float) -> float:
    """Map relative intensity (0.0–1.0+) to a load modifier.

    Below 0.60:  1.0
    0.60–1.00:   linear interpolation 1.0 → 1.8
    Above 1.00:  clamped to 1.8
    """
    if relative_intensity < 0.60:
        return 1.0
    if relative_intensity >= 1.00:
        return 1.8
    # Linear interpolation between 0.60 and 1.00
    t = (relative_intensity - 0.60) / (1.00 - 0.60)
    return 1.0 + t * (1.8 - 1.0)


def adjusted_load_for_intensity(
    raw_load: float,
    weight_kg: float,
    reps: int,
    rpe: float | None,
    estimated_1rm: float | None = None,
) -> tuple[float, float]:
    """Apply an intensity modifier to raw_load based on relative intensity.

    If estimated_1rm is None, estimates it from weight_kg, reps, rpe.
    Returns (adjusted_load, relative_intensity).
    """
    if estimated_1rm is None:
        estimated_1rm = estimate_1rm(weight_kg, reps, rpe)
    relative_intensity = weight_kg / estimated_1rm
    adjusted_load = raw_load * intensity_modifier(relative_intensity)
    return adjusted_load, relative_intensity
