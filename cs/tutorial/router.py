import mimetypes
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from cs.auth import get_cs_user
from cs.tutorial.models import TutorialQueryResponse
from cs.tutorial.service import generate_tutorial_query

router = APIRouter()


@router.post(
    "/projects/{project_id}/tutorial-query",
    response_model=TutorialQueryResponse,
    response_model_exclude_none=True,
)
async def create_tutorial_query(
    project_id: UUID,
    text: Annotated[str, Form()],
    current_screen_id: Annotated[str | None, Form()] = None,
    locale: Annotated[str, Form()] = "de",
    screenshot: Annotated[UploadFile | None, File()] = None,
    user=Depends(get_cs_user),
) -> TutorialQueryResponse:
    query = text.strip()
    if not query:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="text is required.")

    screenshot_data: bytes | None = None
    screenshot_content_type: str | None = None
    if screenshot is not None:
        screenshot_data = await screenshot.read()
        if not screenshot_data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Screenshot is empty.")
        screenshot_content_type = _content_type_for_upload(screenshot)
        if not screenshot_content_type.startswith("image/"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload is not an image.")

    response = await generate_tutorial_query(
        project_id=str(project_id),
        user_id=str(user.id),
        text=query,
        current_screen_id=_clean_optional_form_value(current_screen_id),
        screenshot_data=screenshot_data,
        screenshot_content_type=screenshot_content_type,
        locale=_clean_optional_form_value(locale) or "de",
    )
    if response is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return response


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
