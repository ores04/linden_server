from __future__ import annotations

from math import log
from typing import Literal

from engine.scoring.decay import DECAY_RATES
from engine.scoring.models import BucketScores

BUCKET_NAMES = ("posterior", "quad_knee", "upper_front", "upper_back", "cns")

# First-pass product calibration constants. These translate raw effective
# muscle-load units into frontend-safe 0-100 load units and should only change
# with a score_version bump.
BUCKET_LOAD_SCALE: dict[str, float] = {
    "posterior": 2500.0,
    "quad_knee": 2500.0,
    "upper_front": 1800.0,
    "upper_back": 1800.0,
    "cns": 1200.0,
}


def normalize_bucket_load(bucket: str, muscle_load: float) -> float:
    scale = BUCKET_LOAD_SCALE.get(bucket, 2500.0)
    if muscle_load <= 0.0:
        return 0.0
    return min(100.0, (muscle_load / scale) * 100.0)


def normalize_bucket_scores(bucket_scores: BucketScores) -> BucketScores:
    values = bucket_scores.model_dump()
    return BucketScores(**{
        bucket: normalize_bucket_load(bucket, values.get(bucket, 0.0))
        for bucket in BUCKET_NAMES
    })


def clamp_bucket_scores(bucket_scores: BucketScores) -> BucketScores:
    values = bucket_scores.model_dump()
    return BucketScores(**{
        bucket: max(0.0, min(100.0, float(values.get(bucket, 0.0))))
        for bucket in BUCKET_NAMES
    })


def zero_bucket_scores() -> BucketScores:
    return BucketScores(
        posterior=0.0,
        quad_knee=0.0,
        upper_front=0.0,
        upper_back=0.0,
        cns=0.0,
    )


def bucket_scores_from_mapping(values: dict[str, float] | None) -> BucketScores:
    values = values or {}
    return BucketScores(**{
        bucket: float(values.get(bucket, 0.0) or 0.0)
        for bucket in BUCKET_NAMES
    })


def add_bucket_scores(a: BucketScores, b: BucketScores) -> BucketScores:
    a_values = a.model_dump()
    b_values = b.model_dump()
    return clamp_bucket_scores(BucketScores(**{
        bucket: a_values[bucket] + b_values[bucket]
        for bucket in BUCKET_NAMES
    }))


def bucket_freshness(load: float) -> float:
    return max(0.0, min(100.0, 100.0 - load))


def readiness_from_bucket_scores(bucket_scores: BucketScores) -> float:
    return round(bucket_scores.overall_freshness(), 1)


RecoveryLabel = Literal["fresh", "moderate", "loaded", "fatigued"]


def recovery_label(freshness: float) -> RecoveryLabel:
    if freshness >= 80.0:
        return "fresh"
    if freshness >= 55.0:
        return "moderate"
    if freshness >= 30.0:
        return "loaded"
    return "fatigued"


def recovery_hours_until_fresh(bucket: str, load: float) -> float | None:
    if load <= 20.0:
        return 0.0
    decay_rate = DECAY_RATES["cns"] if bucket == "cns" else DECAY_RATES["muscle"]
    base = 1.0 - decay_rate
    if not 0.0 < base < 1.0:
        return None
    hours = 24.0 * (log(20.0 / load) / log(base))
    return round(max(0.0, hours), 1)
