from calories.intake.models import IntakePipelineInputModel, IntakePipelineOutputModel
from calories.intake_agent import parse_note


async def run_intake_pipeline(req: IntakePipelineInputModel) -> IntakePipelineOutputModel:
    parsed = await parse_note(req.text, req.previous_text)
    return IntakePipelineOutputModel.model_validate(parsed.model_dump())
