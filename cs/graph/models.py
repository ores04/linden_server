from typing import Literal

from pydantic import BaseModel, Field


class HighlightBbox(BaseModel):
    x: float
    y: float
    width: float
    height: float


class ScreenNode(BaseModel):
    id: str
    label: str
    screen_id: str | None = None
    screen_type: str | None = None
    platform: str | None = None
    screenshot_url: str | None = None


class NavigationEdge(BaseModel):
    id: str
    from_screen_id: str
    to_screen_id: str
    from_element_id: str | None = None
    hbbox: HighlightBbox | None = None
    via: str | None = None
    label: str | None = None
    predicted_destination: str | None = None
    confidence: float | None = None


class PotentialEdge(BaseModel):
    id: str
    from_screen_id: str
    from_element_id: str | None = None
    hbbox: HighlightBbox | None = None
    via: str | None = None
    label: str | None = None
    predicted_destination: str | None = None
    confidence: float | None = None


class JobGraphResponse(BaseModel):
    nodes: list[ScreenNode]
    edges: list[NavigationEdge]
    potential_edges: list[PotentialEdge]


class EdgeResolveRequest(BaseModel):
    to_screen_id: str | None = Field(
        default=None,
        description="Destination screen id. Use null to mark the edge unresolved.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"to_screen_id": "44444444-4444-4444-4444-444444444444"},
                {"to_screen_id": None},
            ]
        }
    }


class EdgeResponse(BaseModel):
    id: str
    from_screen_id: str
    to_screen_id: str | None = None
    from_element_id: str | None = None
    hbbox: HighlightBbox | None = None
    via: str | None = None
    label: str | None = None
    predicted_destination: str | None = None
    resolved: bool = False
    confidence: float | None = None


class ResolveEdgeWithScreenResponse(BaseModel):
    screen: ScreenNode
    edge: EdgeResponse
    job_id: str | None = None


class ScreenElementPatchRequest(BaseModel):
    label: str | None = Field(default=None, description="Updated display name for the detected element.")
    leads_to_screen_id: str | None = Field(
        default=None,
        description="Destination screen id for the element navigation. Use null to clear the destination.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "label": "Settings",
                    "leads_to_screen_id": "44444444-4444-4444-4444-444444444444",
                },
                {"leads_to_screen_id": None},
            ]
        }
    }


class ScreenElementPatchResponse(BaseModel):
    screen: ScreenNode
    edge: EdgeResponse | None = None


class AiEditRequest(BaseModel):
    instruction: str = Field(..., description="Typed or frontend-transcribed instruction to resolve.")

    model_config = {
        "json_schema_extra": {
            "examples": [{"instruction": "Rename the Settings icon and connect it to the Settings screen."}]
        }
    }


class AiEditResponse(BaseModel):
    job_id: str
    status: Literal["pending", "processing"]
