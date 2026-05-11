from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from cs.auth import get_cs_user
from cs.graph.models import JobGraphResponse
from cs.graph.service import get_graph
from cs.jobs.service import get_job_status_for_user

router = APIRouter()


@router.get(
    "/jobs/{job_id}/graph",
    response_model=JobGraphResponse,
    response_model_exclude_none=True,
)
async def read_cs_job_graph(job_id: UUID, user=Depends(get_cs_user)) -> JobGraphResponse:
    if await get_job_status_for_user(str(job_id), str(user.id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return await get_graph(str(job_id))
