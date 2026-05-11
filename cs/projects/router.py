from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from cs.auth import get_cs_user
from cs.projects.models import ProjectCreateRequest, ProjectMetricsResponse, ProjectResponse
from cs.projects.service import create_project, get_project, get_project_metrics, list_projects

router = APIRouter()


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_cs_project(
    body: ProjectCreateRequest,
    user=Depends(get_cs_user),
) -> ProjectResponse:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="name is required.")
    return await create_project(
        user_id=str(user.id),
        name=name,
        subtitle=body.subtitle,
        accent=body.accent,
    )


@router.get("/projects", response_model=list[ProjectResponse])
async def list_cs_projects(user=Depends(get_cs_user)) -> list[ProjectResponse]:
    return await list_projects(user_id=str(user.id))


@router.get("/projects/{project_id}", response_model=ProjectResponse)
async def get_cs_project(project_id: UUID, user=Depends(get_cs_user)) -> ProjectResponse:
    project = await get_project(user_id=str(user.id), project_id=str(project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return project


@router.get("/projects/{project_id}/metrics", response_model=list[ProjectMetricsResponse])
async def get_cs_project_metrics(project_id: UUID, user=Depends(get_cs_user)) -> list[ProjectMetricsResponse]:
    metrics = await get_project_metrics(user_id=str(user.id), project_id=str(project_id))
    if metrics is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return metrics
