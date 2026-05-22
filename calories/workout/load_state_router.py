from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from auth import get_current_user
from calories.workout.load_state_models import (
    WorkoutLoadStateResponse,
    WorkoutScoreEventsResponse,
)
from calories.workout.load_state_service import (
    get_workout_load_state_for_user,
    list_workout_score_events_for_user,
)

router = APIRouter(tags=["calories-v2"])


@router.get("/workout-load-state", response_model=WorkoutLoadStateResponse)
async def read_workout_load_state(
    user=Depends(get_current_user),
) -> WorkoutLoadStateResponse:
    return await get_workout_load_state_for_user(user_id=str(user.id))


@router.get("/workout-score-events", response_model=WorkoutScoreEventsResponse)
async def read_workout_score_events(
    limit: int = Query(default=20, ge=1, le=100),
    user=Depends(get_current_user),
) -> WorkoutScoreEventsResponse:
    return await list_workout_score_events_for_user(user_id=str(user.id), limit=limit)
