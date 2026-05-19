from typing import Literal

from pydantic import BaseModel, Field


class BarcodeFoodItem(BaseModel):
    name: str
    portion_size: str | None = None


class BarcodeLookupResponse(BaseModel):
    source: Literal["barcode"] = "barcode"
    barcode: str
    brand: str | None = None
    name: str | None = None
    portion_size: str | None = None
    serving_options: list[str] = Field(default_factory=list)
    items: list[BarcodeFoodItem]
    is_recipe: bool = False
