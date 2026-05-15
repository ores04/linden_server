import asyncio
import mimetypes
import uuid
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from log_events import CSProjectGraphResponseEvent, emit

from cs.auth import get_cs_user
from cs.graph.models import (
    AiEditRequest,
    AiEditResponse,
    EdgeResolveRequest,
    EdgeResponse,
    JobGraphResponse,
    ResolveEdgeWithScreenResponse,
    ScreenElementPatchRequest,
    ScreenElementPatchResponse,
)
from cs.graph.service import (
    delete_edge as delete_project_edge,
    get_project_graph,
    resolve_edge_to_screen,
    resolve_edge_with_new_screen,
    update_edge_destination,
    update_screen_element,
)
from cs.jobs.models import JobCreateResponse, ScreenshotImage
from cs.jobs.service import _update_job, create_job
from cs.processing.service import SCREENSHOT_BUCKET, _public_url_to_string, process_screens
from cs.projects.models import ProjectCreateRequest, ProjectMetricsResponse, ProjectResponse, ScreenResponse
from cs.projects.service import (
    archive_screen,
    create_project,
    delete_project,
    get_project,
    get_project_metrics,
    get_screen,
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
    emit(
        CSProjectGraphResponseEvent(
            project_id=str(project_id),
            user_id=str(user.id),
            response=graph.model_dump(mode="json", exclude_none=True),
        )
    )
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


@router.patch(
    "/projects/{project_id}/edges/{edge_id}",
    response_model=EdgeResponse,
    response_model_exclude_none=True,
    summary="Edit an edge destination",
    description=(
        "Edit an edge destination from the graph or screen detail UI. "
        "Send `{\"to_screen_id\": \"screen-id\"}` to resolve the edge to a screen, "
        "or `{\"to_screen_id\": null}` to mark it unresolved. The response is the "
        "updated edge object, including id, from_screen_id, to_screen_id, "
        "from_element_id, via/label fields, and resolved state."
    ),
)
async def patch_project_edge(
    project_id: UUID,
    edge_id: UUID,
    body: EdgeResolveRequest,
    user=Depends(get_cs_user),
) -> EdgeResponse:
    if await get_project(user_id=str(user.id), project_id=str(project_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    to_screen_id = body.to_screen_id.strip() if body.to_screen_id is not None else None
    if body.to_screen_id is not None and not to_screen_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="to_screen_id is required.")

    if to_screen_id is None:
        edge = await update_edge_destination(
            project_id=str(project_id),
            edge_id=str(edge_id),
            to_screen_id=None,
        )
    else:
        edge = await resolve_edge_to_screen(
            project_id=str(project_id),
            edge_id=str(edge_id),
            to_screen_id=to_screen_id,
        )
    if edge is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge or screen not found.")
    return edge


@router.patch(
    "/projects/{project_id}/screens/{screen_id}/elements/{element_id}",
    response_model=ScreenElementPatchResponse,
    response_model_exclude_none=True,
    summary="Edit a detected screen element",
    description=(
        "Edit a detected element's display name and navigation functionality. "
        "The request body accepts optional `label` and `leads_to_screen_id` fields; "
        "`leads_to_screen_id: null` clears the navigation destination. When navigation "
        "changes, the backend creates or updates the corresponding edge for that "
        "element. The response returns the updated screen node plus the affected edge, "
        "if any."
    ),
)
async def patch_project_screen_element(
    project_id: UUID,
    screen_id: UUID,
    element_id: str,
    body: ScreenElementPatchRequest,
    user=Depends(get_cs_user),
) -> ScreenElementPatchResponse:
    if await get_project(user_id=str(user.id), project_id=str(project_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    fields_set = getattr(body, "model_fields_set", set())
    update_label = "label" in fields_set
    update_navigation = "leads_to_screen_id" in fields_set
    label = body.label.strip() if body.label is not None else None
    if body.label is not None and not label:
        label = None
    leads_to_screen_id = (
        body.leads_to_screen_id.strip() if body.leads_to_screen_id is not None else None
    )
    if body.leads_to_screen_id is not None and not leads_to_screen_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="leads_to_screen_id is required.")

    response = await update_screen_element(
        project_id=str(project_id),
        screen_id=str(screen_id),
        element_id=element_id,
        label=label,
        update_label=update_label,
        leads_to_screen_id=leads_to_screen_id,
        update_navigation=update_navigation,
    )
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Element or screen not found.")
    return response


@router.post(
    "/projects/{project_id}/screens/{screen_id}/ai-edits",
    response_model=AiEditResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit an AI screen edit",
    description=(
        "Submit a typed or frontend-transcribed instruction for AI resolution. "
        "The backend interprets the requested edit against the screen context, updates "
        "elements or edges as needed, and returns a job handle. Read status and results "
        "through the existing job polling contract, such as `GET /jobs/{job_id}`, then "
        "refresh graph data with `GET /projects/{project_id}/graph`."
    ),
)
async def submit_project_screen_ai_edit(
    project_id: UUID,
    screen_id: UUID,
    body: AiEditRequest,
    user=Depends(get_cs_user),
) -> AiEditResponse:
    project = await get_project(user_id=str(user.id), project_id=str(project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    instruction = body.instruction.strip()
    if not instruction:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="instruction is required.")
    if await get_screen(str(project_id), str(screen_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screen not found.")

    # The job row gives clients the same polling contract used by screenshot processing.
    response = await create_job(f"{project.name} AI edit", [], str(project_id))
    return AiEditResponse(job_id=str(response.job_id), status=response.status)


@router.post(
    "/projects/{project_id}/edges/{edge_id}/resolve-with-screen",
    response_model=ResolveEdgeWithScreenResponse,
    response_model_exclude_none=True,
)
async def resolve_project_edge_with_screen(
    project_id: UUID,
    edge_id: UUID,
    image: Annotated[UploadFile, File()],
    label: Annotated[str | None, Form()] = None,
    screen_type: Annotated[str | None, Form()] = None,
    type_: Annotated[str | None, Form(alias="type")] = None,
    user=Depends(get_cs_user),
) -> ResolveEdgeWithScreenResponse:
    project = await get_project(user_id=str(user.id), project_id=str(project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    data = await image.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image is empty.")
    content_type = _content_type_for_upload(image)
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload is not an image.")

    image_data = ScreenshotImage(index=0, filename=image.filename, content_type=content_type, data=data)
    resolved_label = _clean_optional_form_value(label)
    resolved_screen_type = _clean_optional_form_value(screen_type) or _clean_optional_form_value(type_)
    response = await create_job(project.name, [image_data], str(project_id))
    await _update_job(str(response.job_id), {"status": "processing", "error_message": None})
    try:
        screen, edge = await resolve_edge_with_new_screen(
            project_id=str(project_id),
            edge_id=str(edge_id),
            job_id=str(response.job_id),
            image_data=image_data,
            label=resolved_label,
            screen_type=resolved_screen_type,
        )
    except ValueError as exc:
        await _update_job(
            str(response.job_id),
            {"status": "failed", "processed_count": 0, "error_message": str(exc)},
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge not found.") from exc
    except Exception as exc:
        await _update_job(
            str(response.job_id),
            {"status": "failed", "processed_count": 0, "error_message": str(exc)},
        )
        raise

    await _update_job(str(response.job_id), {"status": "complete", "processed_count": 1})
    return ResolveEdgeWithScreenResponse(screen=screen, edge=edge, job_id=str(response.job_id))


@router.delete("/projects/{project_id}/edges/{edge_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cs_project_edge(
    project_id: UUID,
    edge_id: UUID,
    user=Depends(get_cs_user),
) -> None:
    if await get_project(user_id=str(user.id), project_id=str(project_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    deleted = await delete_project_edge(project_id=str(project_id), edge_id=str(edge_id))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edge not found.")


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


def _clean_optional_form_value(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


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
