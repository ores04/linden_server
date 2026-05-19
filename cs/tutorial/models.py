from pydantic import BaseModel, Field


class TutorialScreen(BaseModel):
    id: str
    label: str
    screen_id: str | None = None
    screen_type: str | None = None
    screenshot_url: str | None = None


class TutorialStep(BaseModel):
    screen_id: str
    screen_label: str
    screenshot_url: str | None = None
    instruction: str
    action_element_id: str | None = None
    action_label: str | None = None
    bbox: dict[str, float] | None = None
    edge_id: str | None = None


class TutorialQueryResponse(BaseModel):
    answer_text: str
    needs_clarification: bool = False
    confidence: float = Field(ge=0.0, le=1.0)
    start_screen: TutorialScreen | None = None
    target_screen: TutorialScreen | None = None
    steps: list[TutorialStep] = Field(default_factory=list)
    match_reason: str | None = None
    questions_this_period: int | None = None
