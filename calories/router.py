from fastapi import APIRouter, Depends

from auth import get_current_user
from calories.models import NutriResponse, ProcessNoteRequest
from calories.service import process_note

router = APIRouter(tags=["calories"])


@router.post("/process-note", response_model=NutriResponse)
async def process_note_endpoint(
    req: ProcessNoteRequest,
    _user=Depends(get_current_user),
) -> NutriResponse:
    return await process_note(req)
