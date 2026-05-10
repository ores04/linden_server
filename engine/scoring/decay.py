from __future__ import annotations

from engine.scoring.models import BucketScores

DECAY_RATES: dict[str, float] = {
    "muscle": 0.35,   # 35%/day → ~4 day recovery
    "tendon": 0.15,   # 15%/day → ~10 day recovery
    "cns":    0.30,   # 30%/day → ~5 day recovery
}


def apply_decay(
    current_load: float,
    decay_rate: float,
    hours_elapsed: float,
) -> float:
    """Continuous exponential decay: current_load × (1 - decay_rate) ^ (hours_elapsed / 24).

    Returns 0.0 if result would be negative.
    """
    result = current_load * (1 - decay_rate) ** (hours_elapsed / 24)
    return max(0.0, result)


def apply_bucket_decay(
    bucket_scores: BucketScores,
    hours_elapsed: float,
    decay_rates: dict[str, float] | None = None,
) -> BucketScores:
    """Apply decay to each bucket and return a new BucketScores instance.

    Uses DECAY_RATES if decay_rates is None.
    Applies muscle decay to posterior, quad_knee, upper_front, upper_back scores.
    Applies cns decay to cns score.
    """
    rates = decay_rates if decay_rates is not None else DECAY_RATES
    muscle_rate = rates["muscle"]
    cns_rate = rates["cns"]
    return BucketScores(
        posterior=apply_decay(bucket_scores.posterior, muscle_rate, hours_elapsed),
        quad_knee=apply_decay(bucket_scores.quad_knee, muscle_rate, hours_elapsed),
        upper_front=apply_decay(bucket_scores.upper_front, muscle_rate, hours_elapsed),
        upper_back=apply_decay(bucket_scores.upper_back, muscle_rate, hours_elapsed),
        cns=apply_decay(bucket_scores.cns, cns_rate, hours_elapsed),
    )
