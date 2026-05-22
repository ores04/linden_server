from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BucketLoadResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    bucket: str
    raw_load: float
    muscle_load: float
    tendon_load: float
    eccentric_coeff: float


class LoadResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    exercise_id: str
    total_raw_load: float
    total_adjusted_load: float | None = None
    buckets: list[BucketLoadResult]
    cns_modifier: float = 1.0
    relative_intensity: float | None = None
    intensity_modifier: float | None = None
    confidence: float = 1.0  # 0–1


class BucketScores(BaseModel):
    model_config = ConfigDict(frozen=True)

    posterior: float    # accumulated load; freshness = 100 - load
    quad_knee: float
    upper_front: float
    upper_back: float
    cns: float

    def freshness(self) -> dict[str, float]:
        """Return {bucket: max(0, 100 - load)} for each bucket."""
        return {
            "posterior": max(0.0, 100.0 - self.posterior),
            "quad_knee": max(0.0, 100.0 - self.quad_knee),
            "upper_front": max(0.0, 100.0 - self.upper_front),
            "upper_back": max(0.0, 100.0 - self.upper_back),
            "cns": max(0.0, 100.0 - self.cns),
        }

    def overall_freshness(self, weights: dict[str, float] | None = None) -> float:
        """Weighted average of per-bucket freshness scores.

        If weights is None, equal weighting across four buckets is used.
        """
        scores = self.freshness()
        if weights is None:
            return sum(scores.values()) / len(scores)
        total_weight = sum(weights.get(b, 0.0) for b in scores)
        if total_weight == 0.0:
            return sum(scores.values()) / len(scores)
        return sum(scores[b] * weights.get(b, 0.0) for b in scores) / total_weight


class ScoringResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    bucket_scores: BucketScores
    cns_modifier: float
    confidence: float
    calculated_at: datetime

    @property
    def readiness(self) -> float:
        """Overall readiness score: overall_freshness scaled by CNS modifier, clamped 0–100."""
        raw = self.bucket_scores.overall_freshness() * (1.0 / self.cns_modifier)
        return max(0.0, min(100.0, raw))
