from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

_VALID_BUCKETS = frozenset({"posterior", "quad_knee", "upper_front", "upper_back", "cns"})


class BucketDistribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    posterior: float
    quad_knee: float
    upper_front: float
    upper_back: float
    cns: float

    @model_validator(mode="after")
    def _check_sums_to_one(self) -> "BucketDistribution":
        total = self.posterior + self.quad_knee + self.upper_front + self.upper_back + self.cns
        if abs(total - 1.0) > 0.01:
            raise ValueError(
                f"BucketDistribution weights must sum to 1.0 (±0.01), got {total:.4f}"
            )
        return self

    def weighted(self, value: float) -> dict[str, float]:
        return {
            bucket: value * weight
            for bucket, weight in {
                "posterior": self.posterior,
                "quad_knee": self.quad_knee,
                "upper_front": self.upper_front,
                "upper_back": self.upper_back,
                "cns": self.cns,
            }.items()
            if weight != 0.0
        }


class ExerciseBaseModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    exercise_id: str
    display_name: str
    aliases: list[str] = []
    bucket_distribution: BucketDistribution
    eccentric_coefficients: dict[str, float]
    tendon_coefficient: float
    cns_demand: Literal["low", "medium", "high"]
    load_type: Literal["weight", "bodyweight", "time", "distance"]
    bodyweight_fraction: float = 0.0
    unilateral: bool = False
    cardiac_primary: bool = False
    hyrox_relevance: Literal["high", "medium", "low"] = "medium"
    hyrox_station: str | None = None

    @model_validator(mode="after")
    def _check_eccentric_keys(self) -> "ExerciseBaseModel":
        invalid = set(self.eccentric_coefficients) - _VALID_BUCKETS
        if invalid:
            raise ValueError(
                f"eccentric_coefficients contains invalid bucket keys: {invalid}. "
                f"Valid keys are: {_VALID_BUCKETS}"
            )
        return self
