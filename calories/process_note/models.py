from typing import Literal

from pydantic import BaseModel, Field

from calories.food.models import FoodPipelineOutputModel
from calories.intake.models import IntakePipelineOutputModel
from calories.water.models import WaterPipelineOutputModel
from calories.workout.pipeline_models import WorkoutPipelineOutputModel


class ProcessNotePipelineInputModel(BaseModel):
    text: str
    previous_text: str | None = None
    user_weight_kg: float | None = None
    user_age: int | None = None
    user_sex: Literal["male", "female"] | None = None
    user_height_cm: float | None = None
    lthr: float | None = None


class ProcessNotePipelineErrorModel(BaseModel):
    pipeline: Literal["intake", "infer", "food", "water", "workout", "fan_out"]
    detail: str


class ProcessNotePipelineOutputModel(BaseModel):
    intake: IntakePipelineOutputModel
    food: FoodPipelineOutputModel | None = None
    water: WaterPipelineOutputModel | None = None
    workout: WorkoutPipelineOutputModel | None = None
    errors: list[ProcessNotePipelineErrorModel] = Field(default_factory=list)
