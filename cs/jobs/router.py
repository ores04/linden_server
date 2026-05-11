import mimetypes
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status

from cs.auth import get_cs_user
from cs.jobs.models import JobCreateResponse, JobStatusResponse, ScreenshotImage
from cs.jobs.service import create_job, get_job_status_for_user
from cs.processing.service import process_screens
from cs.projects.service import get_project

router = APIRouter()


@router.post("/jobs", response_model=JobCreateResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_cs_job(
    background_tasks: BackgroundTasks,
    app_name: Annotated[str, Form()],
    project_id: Annotated[str, Form()],
    images: Annotated[list[UploadFile], File()],
    user=Depends(get_cs_user),
) -> JobCreateResponse:
    cleaned_app_name = app_name.strip()
    cleaned_project_id = project_id.strip()
    if not cleaned_app_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="app_name is required.",
        )
    if not cleaned_project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="project_id is required.",
        )
    if await get_project(user_id=str(user.id), project_id=cleaned_project_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if not images:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one image is required.",
        )

    image_data_list: list[ScreenshotImage] = []
    for index, image in enumerate(images):
        data = await image.read()
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Image at index {index} is empty.",
            )
        content_type = _content_type_for_upload(image)
        if not content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Upload at index {index} is not an image.",
            )
        image_data_list.append(
            ScreenshotImage(
                index=index,
                filename=image.filename,
                content_type=content_type,
                data=data,
            )
        )

    response = await create_job(cleaned_app_name, image_data_list, cleaned_project_id)
    background_tasks.add_task(process_screens, str(response.job_id), image_data_list, cleaned_project_id)
    return response


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def read_cs_job(job_id: UUID, user=Depends(get_cs_user)) -> JobStatusResponse:
    response = await get_job_status_for_user(str(job_id), str(user.id))
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return response


def _content_type_for_upload(upload: UploadFile) -> str:
    if upload.content_type and upload.content_type != "application/octet-stream":
        return upload.content_type
    if upload.filename:
        guessed, _ = mimetypes.guess_type(upload.filename)
        if guessed:
            return guessed
    return "image/png"
