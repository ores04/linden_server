import mimetypes
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from auth import get_current_user
from calories.process_image.models import ProcessImageResponse
from calories.process_image.service import analyse_food_image

_MAX_BYTES = 10 * 1024 * 1024

router = APIRouter(tags=["calories-v2"])


@router.post("/process-image", response_model=ProcessImageResponse)
async def process_image_endpoint(
    image: Annotated[UploadFile, File()],
    _user=Depends(get_current_user),
) -> ProcessImageResponse:
    data = await image.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image file is empty.")
    if len(data) > _MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Image exceeds 10 MB.")
    content_type = _resolve_content_type(image)
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Not a recognised image type.")
    return await analyse_food_image(data, content_type)


def _resolve_content_type(upload: UploadFile) -> str:
    if upload.content_type and upload.content_type != "application/octet-stream":
        return upload.content_type
    if upload.filename:
        guessed, _ = mimetypes.guess_type(upload.filename)
        if guessed:
            return guessed
    return "image/jpeg"
