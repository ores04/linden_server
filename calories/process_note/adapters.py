from calories.models import (
    ComposedNutriResponse,
    FoodNutriResponse,
    WaterNutriResponse,
    WorkoutNutriResponse,
)
from calories.process_note.models import ProcessNotePipelineOutputModel


def adapt_process_note_output_to_legacy_response(
    output: ProcessNotePipelineOutputModel,
) -> ComposedNutriResponse:
    """Deprecated compatibility adapter for the legacy process-note endpoint.

    Remove together with POST /calories/process-note after clients migrate to
    POST /v2/calories/process-note.
    """
    food = (
        FoodNutriResponse.model_validate(output.food.model_dump())
        if output.food is not None
        else None
    )
    water = (
        WaterNutriResponse.model_validate(output.water.model_dump())
        if output.water is not None
        else None
    )
    workout = (
        WorkoutNutriResponse.model_validate(
            {
                **output.workout.model_dump(exclude={"recovery_carbs_g", "score_job_id"}),
                "carbs_g": output.workout.recovery_carbs_g,
            }
        )
        if output.workout is not None
        else None
    )
    return ComposedNutriResponse(food=food, water=water, workout=workout)
