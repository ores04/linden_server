from fastapi import APIRouter, BackgroundTasks, Depends

from auth import get_current_user
from calories.process_note.models import (
    ProcessNotePipelineInputModel,
    ProcessNotePipelineOutputModel,
)
from calories.process_note.service import run_process_note_pipeline

router = APIRouter(tags=["calories-v2"])


@router.post("/process-note", response_model=ProcessNotePipelineOutputModel)
async def process_note_v2_endpoint(
    req: ProcessNotePipelineInputModel,
    background_tasks: BackgroundTasks,
    user=Depends(get_current_user),
) -> ProcessNotePipelineOutputModel:
    return await run_process_note_pipeline(req, user_id=str(user.id), background_tasks=background_tasks)
