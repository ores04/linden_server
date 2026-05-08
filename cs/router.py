import mimetypes
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status

from cs.models import JobCreateResponse, JobGraphResponse, JobStatusResponse, ScreenshotImage
from cs.service import create_job, get_job_graph, get_job_status, process_screens

router = APIRouter(prefix="/cs", tags=["cs"])


@router.post("/jobs", response_model=JobCreateResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_cs_job(
    background_tasks: BackgroundTasks,
    app_name: Annotated[str, Form()],
    images: Annotated[list[UploadFile], File()],
) -> JobCreateResponse:
    cleaned_app_name = app_name.strip()
    if not cleaned_app_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="app_name is required.",
        )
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

    response = await create_job(cleaned_app_name, image_data_list)
    background_tasks.add_task(process_screens, str(response.job_id), image_data_list)
    return response


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def read_cs_job(job_id: UUID) -> JobStatusResponse:
    response = await get_job_status(str(job_id))
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return response


@router.get(
    "/jobs/{job_id}/graph",
    response_model=JobGraphResponse,
    response_model_exclude_none=True,
)
async def read_cs_job_graph(job_id: UUID) -> JobGraphResponse:
    response = await get_job_graph(str(job_id))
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
