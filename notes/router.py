from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from auth import get_current_user
from notes.models import VoiceNoteResponse
from notes.service import process_voice_note

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post(
    "/process-voice",
    response_model=VoiceNoteResponse,
    response_model_exclude_none=True,
)
async def process_voice_note_endpoint(
    audio: UploadFile | None = File(default=None),
    locale: str = Form(default="en"),
    timezone: str | None = Form(default=None),
    recorded_at: str | None = Form(default=None),
    _user=Depends(get_current_user),
) -> VoiceNoteResponse:
    if audio is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required audio file.",
        )
    return await process_voice_note(
        audio,
        locale=locale,
        timezone=timezone,
        recorded_at=_validate_recorded_at(recorded_at),
    )


def _validate_recorded_at(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="recorded_at must be an ISO timestamp.",
        ) from exc
