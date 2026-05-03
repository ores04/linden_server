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
        WorkoutNutriResponse.model_validate(output.workout.model_dump())
        if output.workout is not None
        else None
    )
    return ComposedNutriResponse(food=food, water=water, workout=workout)
