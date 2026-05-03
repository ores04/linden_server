from calories.water.models import WaterPipelineInputModel, WaterPipelineOutputModel
from calories.water_agent import estimate_water_note


async def run_water_pipeline(req: WaterPipelineInputModel) -> WaterPipelineOutputModel:
    water = await estimate_water_note(", ".join(req.water_items))
    return WaterPipelineOutputModel(
        amount_ml=water.amount_ml,
        reasoning=water.reasoning,
        source=water.source,
    )
