from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum, auto
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from calories.models import FoodNutriResponse, ProcessNoteRequest, WaterNutriResponse, WorkoutNutriResponse


class ProcessingState(StrEnum):
    CLASSIFYING = auto()
    FOOD_INFERRING = auto()
    FOOD_DETERMINING = auto()
    FOOD_SEARCHING = auto()
    FOOD_EXTRACTING = auto()
    FOOD_RECIPE_SEARCHING = auto()
    WORKOUT_PROCESSING = auto()
    WATER_PROCESSING = auto()
    DONE = auto()
    ERROR = auto()


@dataclass
class StateContext:
    request: ProcessNoteRequest
    state: ProcessingState = field(default=ProcessingState.CLASSIFYING)
    input_class: Literal["food", "workout", "water"] | None = None
    search_raw: str | None = None
    search_query: str | None = None
    search_type: Literal["restaurant", "recipe"] | None = None
    portion_size: float = 1.0
    result: FoodNutriResponse | WorkoutNutriResponse | WaterNutriResponse | None = None
    error: Exception | None = None

    def transition_to(self, new_state: ProcessingState) -> None:
        from log_events import StateTransitionEvent, emit

        emit(StateTransitionEvent(from_state=self.state, to_state=new_state))
        self.state = new_state
