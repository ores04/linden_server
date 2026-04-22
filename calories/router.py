from fastapi import APIRouter, Depends

from auth import get_current_user
from calories.models import ComposedNutriResponse, ProcessNoteRequest
from calories.service import process_note

router = APIRouter(tags=["calories"])


@router.post("/process-note", response_model=ComposedNutriResponse)
async def process_note_endpoint(
    req: ProcessNoteRequest,
    _user=Depends(get_current_user),
) -> ComposedNutriResponse:
    return await process_note(req)
