from typing import Literal

from pydantic import BaseModel


class WaterPipelineInputModel(BaseModel):
    water_items: list[str]


class WaterPipelineOutputModel(BaseModel):
    type: Literal["water"] = "water"
    amount_ml: int
    reasoning: str
    source: Literal["direct", "estimated"]
