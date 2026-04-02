from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum, auto
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from calories.models import FoodNutriResponse, ProcessNoteRequest, WorkoutNutriResponse


class ProcessingState(StrEnum):
    CLASSIFYING = auto()
    FOOD_INFERRING = auto()
    FOOD_DETERMINING = auto()
    FOOD_SEARCHING = auto()
    FOOD_EXTRACTING = auto()
    WORKOUT_PROCESSING = auto()
    DONE = auto()
    ERROR = auto()


@dataclass
class StateContext:
    request: ProcessNoteRequest
    state: ProcessingState = field(default=ProcessingState.CLASSIFYING)
    input_class: Literal["food", "workout"] | None = None
    search_raw: str | None = None
    search_query: str | None = None
    result: FoodNutriResponse | WorkoutNutriResponse | None = None
    error: Exception | None = None

    def transition_to(self, new_state: ProcessingState) -> None:
        from log_events import StateTransitionEvent, emit

        emit(StateTransitionEvent(from_state=self.state, to_state=new_state))
        self.state = new_state
