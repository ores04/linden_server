from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from auth import get_current_user
from calories.workout.score_models import WorkoutScoreJobStatusResponse
from calories.workout.score_service import get_workout_score_job_for_user

router = APIRouter(tags=["calories-v2"])


@router.get("/workout-score-jobs/{job_id}", response_model=WorkoutScoreJobStatusResponse)
async def read_workout_score_job(
    job_id: UUID,
    user=Depends(get_current_user),
) -> WorkoutScoreJobStatusResponse:
    response = await get_workout_score_job_for_user(job_id=str(job_id), user_id=str(user.id))
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout score job not found.")
    return response
