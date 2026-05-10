from dataclasses import dataclass, field
from typing import Any


@dataclass
class AthleteProfile:
    bodyweight_kg: float = 80.0
    age: int = 30
    sex: str = "male"


@dataclass
class SessionFixture:
    exercise_id: str
    sets: int
    reps: int
    weight_kg: float
    rpe: float | None = None
    day_offset: int = 0        # days from start of scenario
    duration_minutes: float | None = None
    avg_hr: float | None = None


ATHLETE_DEFAULT = AthleteProfile()

SCENARIO_HEAVY_POSTERIOR_WEEK: list[SessionFixture] = [
    SessionFixture("romanian_deadlift", sets=4, reps=6,
      weight_kg=90,  rpe=7, day_offset=0),
    SessionFixture("romanian_deadlift", sets=4, reps=6,
      weight_kg=95,  rpe=8, day_offset=2),
    SessionFixture("romanian_deadlift", sets=5, reps=5,
      weight_kg=100, rpe=9, day_offset=4),
]

SCENARIO_HYROX_RACE_THEN_REST: list[SessionFixture] = [
    SessionFixture("hyrox_race_simulation", sets=1, reps=1,
      weight_kg=0, rpe=9, day_offset=0, duration_minutes=75),
]

SCENARIO_ZONE2_ONLY_WEEK: list[SessionFixture] = [
    SessionFixture("run_easy", sets=1, reps=1,
      weight_kg=0, day_offset=0, duration_minutes=60, avg_hr=138),
    SessionFixture("run_easy", sets=1, reps=1,
      weight_kg=0, day_offset=2, duration_minutes=45, avg_hr=135),
    SessionFixture("run_easy", sets=1, reps=1,
      weight_kg=0, day_offset=4, duration_minutes=75, avg_hr=140),
]
