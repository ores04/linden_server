from __future__ import annotations

from calories.models import ComposedNutriResponse, ProcessNoteRequest
from calories.process_note.adapters import adapt_process_note_output_to_legacy_response
from calories.process_note.models import ProcessNotePipelineInputModel
from calories.process_note.service import run_process_note_pipeline


async def process_note(req: ProcessNoteRequest) -> ComposedNutriResponse:
    """Deprecated legacy adapter for POST /calories/process-note.

    Keep this wrapper until all clients consume POST /v2/calories/process-note
    directly, then remove it with the legacy models in calories.models.
    """
    pipeline_input = ProcessNotePipelineInputModel.model_validate(req.model_dump())
    output = await run_process_note_pipeline(pipeline_input)
    return adapt_process_note_output_to_legacy_response(output)
