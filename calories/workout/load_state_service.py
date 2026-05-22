from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from db import supabase_admin
from engine.scoring.decay import apply_bucket_decay
from engine.scoring.models import BucketScores
from engine.scoring.normalization import (
    BUCKET_NAMES,
    add_bucket_scores,
    bucket_freshness,
    bucket_scores_from_mapping,
    readiness_from_bucket_scores,
    recovery_hours_until_fresh,
    recovery_label,
    zero_bucket_scores,
)
from calories.workout.load_state_models import (
    WorkoutLoadStateResponse,
    WorkoutScoreEventSummary,
    WorkoutScoreEventsResponse,
)
from calories.workout.score_models import (
    WORKOUT_SCORE_VERSION,
    WorkoutScoreBucketState,
)


@dataclass(frozen=True)
class WorkoutLoadStateMutation:
    before_scores: BucketScores
    after_scores: BucketScores
    readiness_before: float
    readiness_after: float
    generated_at: datetime


async def get_workout_load_state_for_user(
    *,
    user_id: str,
    now: datetime | None = None,
) -> WorkoutLoadStateResponse:
    generated_at = _utc(now)
    row = await _fetch_load_state_row(user_id)
    if row is None:
        scores = zero_bucket_scores()
        confidence = 0.0
        last_updated_at = generated_at
    else:
        stored_scores = _scores_from_state_row(row)
        last_updated_at = _parse_datetime(row.get("last_updated_at")) or generated_at
        scores = _decay_scores(stored_scores, last_updated_at, generated_at)
        confidence = float(row.get("confidence") or 0.0)

    return WorkoutLoadStateResponse(
        bucket_load_state=bucket_state_from_scores(scores),
        readiness=readiness_from_bucket_scores(scores),
        confidence=round(max(0.0, min(1.0, confidence)), 3),
        last_updated_at=last_updated_at,
        score_version=WORKOUT_SCORE_VERSION,
    )


async def list_workout_score_events_for_user(
    *,
    user_id: str,
    limit: int = 20,
) -> WorkoutScoreEventsResponse:
    safe_limit = max(1, min(limit, 100))

    def _query() -> list[dict[str, Any]]:
        response = (
            supabase_admin.schema("linden_public")
            .table("workout_score_events")
            .select(
                "id,workout_score_job_id,created_at,"
                "readiness_before,readiness_after,bucket_load_delta"
            )
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(safe_limit)
            .execute()
        )
        return response.data or []

    rows = await asyncio.to_thread(_query)
    return WorkoutScoreEventsResponse(
        events=[WorkoutScoreEventSummary.model_validate(row) for row in rows]
    )


async def apply_workout_load_delta(
    *,
    user_id: str,
    workout_score_job_id: str,
    bucket_load_delta: dict[str, float],
    confidence: float,
    cns_modifier: float,
    score_version: str = WORKOUT_SCORE_VERSION,
    generated_at: datetime | None = None,
) -> WorkoutLoadStateMutation:
    now = _utc(generated_at)
    existing_row = await _fetch_load_state_row(user_id)
    if existing_row is None:
        stored_scores = zero_bucket_scores()
        last_updated_at = now
    else:
        stored_scores = _scores_from_state_row(existing_row)
        last_updated_at = _parse_datetime(existing_row.get("last_updated_at")) or now

    before_scores = _decay_scores(stored_scores, last_updated_at, now)
    delta_scores = bucket_scores_from_mapping(bucket_load_delta)
    after_scores = add_bucket_scores(before_scores, delta_scores)
    readiness_before = readiness_from_bucket_scores(before_scores)
    readiness_after = readiness_from_bucket_scores(after_scores)

    # Supabase REST calls are not a transaction here. If overlapping jobs for
    # the same user become common, move this read/decay/write into a Postgres RPC
    # with a row-level lock.
    await _save_load_state_row(
        user_id=user_id,
        scores=after_scores,
        confidence=confidence,
        now=now,
        score_version=score_version,
    )
    await _insert_score_event(
        user_id=user_id,
        workout_score_job_id=workout_score_job_id,
        bucket_load_delta=delta_scores.model_dump(),
        before_scores=before_scores,
        after_scores=after_scores,
        readiness_before=readiness_before,
        readiness_after=readiness_after,
        confidence=confidence,
        cns_modifier=cns_modifier,
        score_version=score_version,
        now=now,
    )

    return WorkoutLoadStateMutation(
        before_scores=before_scores,
        after_scores=after_scores,
        readiness_before=readiness_before,
        readiness_after=readiness_after,
        generated_at=now,
    )


def bucket_state_from_scores(scores: BucketScores) -> dict[str, WorkoutScoreBucketState]:
    values = scores.model_dump()
    state: dict[str, WorkoutScoreBucketState] = {}
    for bucket in BUCKET_NAMES:
        load = round(max(0.0, min(100.0, float(values.get(bucket, 0.0)))), 3)
        freshness = round(bucket_freshness(load), 3)
        state[bucket] = WorkoutScoreBucketState(
            load=load,
            freshness=freshness,
            label=recovery_label(freshness),
            recovery_hours_estimate=recovery_hours_until_fresh(bucket, load),
        )
    return state


async def _fetch_load_state_row(user_id: str) -> dict[str, Any] | None:
    def _query() -> dict[str, Any] | None:
        response = (
            supabase_admin.schema("linden_public")
            .table("workout_load_state")
            .select(
                "user_id,posterior,quad_knee,upper_front,upper_back,cns,"
                "confidence,last_updated_at,score_version"
            )
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else None

    return await asyncio.to_thread(_query)


async def _save_load_state_row(
    *,
    user_id: str,
    scores: BucketScores,
    confidence: float,
    now: datetime,
    score_version: str,
) -> None:
    row = {
        "user_id": user_id,
        **scores.model_dump(),
        "confidence": max(0.0, min(1.0, confidence)),
        "last_updated_at": now.isoformat(),
        "score_version": score_version,
    }

    def _query() -> None:
        supabase_admin.schema("linden_public").table("workout_load_state").upsert(row).execute()

    await asyncio.to_thread(_query)


async def _insert_score_event(
    *,
    user_id: str,
    workout_score_job_id: str,
    bucket_load_delta: dict[str, float],
    before_scores: BucketScores,
    after_scores: BucketScores,
    readiness_before: float,
    readiness_after: float,
    confidence: float,
    cns_modifier: float,
    score_version: str,
    now: datetime,
) -> None:
    row = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "workout_score_job_id": workout_score_job_id,
        "bucket_load_delta": bucket_load_delta,
        "bucket_load_state_before": {
            bucket: state.model_dump()
            for bucket, state in bucket_state_from_scores(before_scores).items()
        },
        "bucket_load_state_after": {
            bucket: state.model_dump()
            for bucket, state in bucket_state_from_scores(after_scores).items()
        },
        "readiness_before": readiness_before,
        "readiness_after": readiness_after,
        "confidence": max(0.0, min(1.0, confidence)),
        "cns_modifier": cns_modifier,
        "score_version": score_version,
        "created_at": now.isoformat(),
    }

    def _query() -> None:
        supabase_admin.schema("linden_public").table("workout_score_events").insert(row).execute()

    await asyncio.to_thread(_query)


def _scores_from_state_row(row: dict[str, Any]) -> BucketScores:
    return bucket_scores_from_mapping({
        bucket: float(row.get(bucket) or 0.0)
        for bucket in BUCKET_NAMES
    })


def _decay_scores(scores: BucketScores, last_updated_at: datetime, now: datetime) -> BucketScores:
    hours_elapsed = max(0.0, (now - last_updated_at).total_seconds() / 3600.0)
    return apply_bucket_decay(scores, hours_elapsed)


def _parse_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return _utc(value)
    if not isinstance(value, str) or not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        return _utc(datetime.fromisoformat(text))
    except ValueError:
        return None


def _utc(value: datetime | None = None) -> datetime:
    dt = value or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
