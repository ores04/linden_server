from __future__ import annotations

from engine.exercises.models import ExerciseBaseModel
from engine.scoring.intensity import adjusted_load_for_intensity, intensity_modifier, rpe_load_modifier
from engine.scoring.models import BucketLoadResult, BucketScores, LoadResult

_CNS_MODIFIER: dict[str, float] = {
    "low": 1.0,
    "medium": 1.1,
    "high": 1.3,
}

_RPE_HIGH_THRESHOLD = 9.0
_RPE_HIGH_INCREMENT = 0.1


def calculate_raw_load(
    sets: int,
    reps: int,
    weight_kg: float,
    load_type: str,
    bodyweight_kg: float = 0.0,
    bodyweight_fraction: float = 0.0,
    unilateral: bool = False,
) -> float:
    """Compute raw mechanical load for a set/rep scheme.

    load_type "weight":   sets × reps × (weight_kg + bodyweight_kg × bodyweight_fraction)
    load_type "time":     sets × reps  (reps treated as seconds)
    load_type "distance": sets × reps  (reps treated as metres)

    Unilateral movements are doubled after the load_type calculation to reflect
    that each limb performs the full movement independently.
    """
    if load_type == "weight":
        load = sets * reps * (weight_kg + bodyweight_kg * bodyweight_fraction)
    elif load_type in ("time", "distance"):
        load = sets * reps
    else:
        load = sets * reps * (weight_kg + bodyweight_kg * bodyweight_fraction)

    if unilateral:
        load *= 2.0

    return load


def calculate_muscle_load(raw_load: float, eccentric_coeff: float) -> float:
    """Scale raw load by the eccentric coefficient to get effective muscle load."""
    return raw_load * eccentric_coeff


def calculate_tendon_load(muscle_load: float, tendon_coeff: float) -> float:
    """Scale muscle load by the tendon coefficient to get effective tendon load."""
    return muscle_load * tendon_coeff


def distribute_to_buckets(
    exercise: ExerciseBaseModel,
    raw_load: float,
) -> list[BucketLoadResult]:
    """Distribute raw load across each non-zero bucket in the exercise's distribution.

    For each bucket with distribution_weight > 0:
      - bucket_raw  = raw_load × distribution_weight
      - eccentric   = exercise.eccentric_coefficients.get(bucket, 1.0)
      - muscle_load = bucket_raw × eccentric
      - tendon_load = muscle_load × exercise.tendon_coefficient
    """
    results: list[BucketLoadResult] = []
    distribution = exercise.bucket_distribution.model_dump()

    for bucket, weight in distribution.items():
        if weight <= 0.0:
            continue
        bucket_raw = raw_load * weight
        eccentric = exercise.eccentric_coefficients.get(bucket, 1.0)
        muscle = calculate_muscle_load(bucket_raw, eccentric)
        tendon = calculate_tendon_load(muscle, exercise.tendon_coefficient)
        results.append(BucketLoadResult(
            bucket=bucket,
            raw_load=bucket_raw,
            muscle_load=muscle,
            tendon_load=tendon,
            eccentric_coeff=eccentric,
        ))

    return results


def buckets_to_scores(buckets: list[BucketLoadResult]) -> BucketScores:
    """Aggregate a list of BucketLoadResult into a BucketScores.

    Sums muscle_load per bucket. All five distribution buckets map 1:1
    to BucketScores fields.
    """
    totals: dict[str, float] = {
        "posterior": 0.0,
        "quad_knee": 0.0,
        "upper_front": 0.0,
        "upper_back": 0.0,
        "cns": 0.0,
    }
    for b in buckets:
        if b.bucket in totals:
            totals[b.bucket] += b.muscle_load
    return BucketScores(**totals)


def calculate_session_load(
    exercise: ExerciseBaseModel,
    sets: int,
    reps: int,
    weight_kg: float,
    bodyweight_kg: float = 0.0,
    rpe: float | None = None,
) -> LoadResult:
    """Compute full load breakdown for one exercise within a session.

    Steps:
      1. raw_load      = calculate_raw_load(...)
      2. adjusted_load = weighted intensity modifier or RPE modifier
      3. buckets       = distribute_to_buckets(exercise, adjusted_load)
      4. cns_modifier  = base from exercise.cns_demand; +0.1 if rpe >= 9
      5. Return LoadResult
    """
    raw_load = calculate_raw_load(
        sets=sets,
        reps=reps,
        weight_kg=weight_kg,
        load_type=exercise.load_type,
        bodyweight_kg=bodyweight_kg,
        bodyweight_fraction=exercise.bodyweight_fraction,
        unilateral=exercise.unilateral,
    )

    relative_intensity: float | None = None
    load_modifier = 1.0
    adjusted_load = raw_load

    if exercise.load_type == "weight" and weight_kg > 0.0 and reps > 0:
        adjusted_load, relative_intensity = adjusted_load_for_intensity(
            raw_load=raw_load,
            weight_kg=weight_kg,
            reps=reps,
            rpe=rpe,
        )
        load_modifier = intensity_modifier(relative_intensity)
    else:
        load_modifier = rpe_load_modifier(rpe)
        adjusted_load = raw_load * load_modifier

    buckets = distribute_to_buckets(exercise, adjusted_load)

    cns_modifier = _CNS_MODIFIER.get(exercise.cns_demand, 1.0)
    if rpe is not None and rpe >= _RPE_HIGH_THRESHOLD:
        cns_modifier += _RPE_HIGH_INCREMENT

    return LoadResult(
        exercise_id=exercise.exercise_id,
        total_raw_load=raw_load,
        total_adjusted_load=adjusted_load,
        buckets=buckets,
        cns_modifier=cns_modifier,
        relative_intensity=relative_intensity,
        intensity_modifier=load_modifier,
    )
