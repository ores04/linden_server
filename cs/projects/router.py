import asyncio
import mimetypes
import uuid
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status

from cs.auth import get_cs_user
from cs.graph.models import JobGraphResponse
from cs.graph.service import get_project_graph
from cs.jobs.models import JobCreateResponse, ScreenshotImage
from cs.jobs.service import create_job
from cs.processing.service import SCREENSHOT_BUCKET, _public_url_to_string, process_screens
from cs.projects.models import ProjectCreateRequest, ProjectMetricsResponse, ProjectResponse, ScreenResponse
from cs.projects.service import (
    archive_screen,
    create_project,
    delete_project,
    get_project,
    get_project_metrics,
    list_projects,
    update_screen,
)
from cs.supabase_client import get_supabase_client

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


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cs_project(project_id: UUID, user=Depends(get_cs_user)) -> None:
    deleted = await delete_project(user_id=str(user.id), project_id=str(project_id))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")


@router.get("/projects/{project_id}/metrics", response_model=list[ProjectMetricsResponse])
async def get_cs_project_metrics(project_id: UUID, user=Depends(get_cs_user)) -> list[ProjectMetricsResponse]:
    metrics = await get_project_metrics(user_id=str(user.id), project_id=str(project_id))
    if metrics is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return metrics


@router.get("/projects/{project_id}/graph", response_model=JobGraphResponse, response_model_exclude_none=True)
async def get_cs_project_graph(project_id: UUID, user=Depends(get_cs_user)) -> JobGraphResponse:
    graph = await get_project_graph(project_id=str(project_id), user_id=str(user.id))
    if graph is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return graph


@router.post(
    "/projects/{project_id}/screens",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_project_screen(
    project_id: UUID,
    background_tasks: BackgroundTasks,
    screenshot: Annotated[UploadFile, File()],
    app_name: Annotated[str | None, Form()] = None,
    user=Depends(get_cs_user),
) -> JobCreateResponse:
    project = await get_project(user_id=str(user.id), project_id=str(project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    data = await screenshot.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Screenshot is empty.")
    content_type = _content_type_for_upload(screenshot)
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload is not an image.")

    name = (app_name or "").strip() or project.name
    image_data_list = [
        ScreenshotImage(index=0, filename=screenshot.filename, content_type=content_type, data=data)
    ]
    response = await create_job(name, image_data_list, str(project_id))
    background_tasks.add_task(process_screens, str(response.job_id), image_data_list, str(project_id))
    return response


@router.patch("/projects/{project_id}/screens/{screen_id}", response_model=ScreenResponse)
async def patch_project_screen(
    project_id: UUID,
    screen_id: UUID,
    label: Annotated[str | None, Form()] = None,
    screen_type: Annotated[str | None, Form()] = None,
    screenshot: Annotated[UploadFile | None, File()] = None,
    user=Depends(get_cs_user),
) -> ScreenResponse:
    if await get_project(user_id=str(user.id), project_id=str(project_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    new_screenshot_url: str | None = None
    if screenshot is not None:
        data = await screenshot.read()
        if not data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Screenshot is empty.")
        content_type = _content_type_for_upload(screenshot)
        if not content_type.startswith("image/"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload is not an image.")
        new_screenshot_url = await _upload_replacement_screenshot(
            project_id=str(project_id),
            screen_db_id=str(screen_id),
            data=data,
            content_type=content_type,
            filename=screenshot.filename,
        )

    screen = await update_screen(
        str(project_id),
        str(screen_id),
        label=label,
        screen_type=screen_type,
        screenshot_url=new_screenshot_url,
    )
    if screen is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screen not found.")
    return screen


@router.delete("/projects/{project_id}/screens/{screen_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_screen(
    project_id: UUID,
    screen_id: UUID,
    user=Depends(get_cs_user),
) -> None:
    if await get_project(user_id=str(user.id), project_id=str(project_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    archived = await archive_screen(str(project_id), str(screen_id))
    if not archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screen not found.")


def _content_type_for_upload(upload: UploadFile) -> str:
    if upload.content_type and upload.content_type != "application/octet-stream":
        return upload.content_type
    if upload.filename:
        guessed, _ = mimetypes.guess_type(upload.filename)
        if guessed:
            return guessed
    return "image/png"


async def _upload_replacement_screenshot(
    project_id: str,
    screen_db_id: str,
    data: bytes,
    content_type: str,
    filename: str | None,
) -> str:
    if filename:
        suffix = Path(filename).suffix.lower()
        ext = suffix if suffix in {".gif", ".jpeg", ".jpg", ".png", ".webp"} else ""
    else:
        ext = ""
    if not ext:
        ext = mimetypes.guess_extension(content_type) or ".png"

    storage_path = f"{project_id}/screens/{screen_db_id}-{uuid.uuid4()}{ext}"

    def _upload():
        bucket = get_supabase_client().storage.from_(SCREENSHOT_BUCKET)
        bucket.upload(
            path=storage_path,
            file=data,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        return bucket.get_public_url(storage_path)

    public_url = await asyncio.to_thread(_upload)
    return _public_url_to_string(public_url)
