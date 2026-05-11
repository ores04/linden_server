from pydantic import BaseModel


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
    confidence: float | None = None


class PotentialEdge(BaseModel):
    id: str
    from_screen_id: str
    from_element_id: str | None = None
    predicted_destination: str | None = None
    confidence: float | None = None


class JobGraphResponse(BaseModel):
    nodes: list[ScreenNode]
    edges: list[NavigationEdge]
    potential_edges: list[PotentialEdge]
