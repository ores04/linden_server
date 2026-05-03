from fastapi import APIRouter, Depends

from auth import get_current_user
from calories.models import ComposedNutriResponse, ProcessNoteRequest
from calories.service import process_note

router = APIRouter(tags=["calories"])


@router.post(
    "/process-note",
    response_model=ComposedNutriResponse,
    deprecated=True,
    description=(
        "Deprecated legacy process-note response. "
        "Use POST /v2/calories/process-note for the canonical pipeline response."
    ),
)
async def process_note_endpoint(
    req: ProcessNoteRequest,
    _user=Depends(get_current_user),
) -> ComposedNutriResponse:
    return await process_note(req)
