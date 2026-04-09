from pydantic_evals import Case, Dataset

from calories.models import NutriResponse, ProcessNoteRequest
from evals.evaluators import (
    CaloriesInRange,
    HasReasoning,
    TypeCorrect,
    WaterMlInRange,
    WorkoutMethodCorrect,
    WorkoutRangeValid,
)

# ── Food dataset ───────────────────────────────────────────────────────────────

food_dataset: Dataset[ProcessNoteRequest, NutriResponse, dict] = Dataset(
    name="food",
    cases=[
        Case(
            name="apple",
            inputs=ProcessNoteRequest(text="apple"),
            metadata={"expected_type": "food", "cal_range": (65, 110)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="banana",
            inputs=ProcessNoteRequest(text="banana"),
            metadata={"expected_type": "food", "cal_range": (80, 135)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="2-eggs",
            inputs=ProcessNoteRequest(text="2 eggs scrambled"),
            metadata={"expected_type": "food", "cal_range": (140, 230)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="oatmeal",
            inputs=ProcessNoteRequest(text="bowl of oatmeal with milk"),
            metadata={"expected_type": "food", "cal_range": (200, 380)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="chicken-100g",
            inputs=ProcessNoteRequest(text="100g chicken breast grilled"),
            metadata={"expected_type": "food", "cal_range": (140, 200)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="big-mac",
            inputs=ProcessNoteRequest(text="Big Mac"),
            metadata={"expected_type": "food", "cal_range": (490, 620)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="rice-200g",
            inputs=ProcessNoteRequest(text="200g white rice cooked"),
            metadata={"expected_type": "food", "cal_range": (220, 290)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="milk-250ml",
            inputs=ProcessNoteRequest(text="glass of whole milk 250ml"),
            metadata={"expected_type": "food", "cal_range": (140, 185)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="bread-slice",
            inputs=ProcessNoteRequest(text="slice of whole wheat bread"),
            metadata={"expected_type": "food", "cal_range": (65, 120)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="olive-oil-tbsp",
            inputs=ProcessNoteRequest(text="tablespoon of olive oil"),
            metadata={"expected_type": "food", "cal_range": (110, 140)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="greek-yogurt-150g",
            inputs=ProcessNoteRequest(text="150g Greek yogurt plain"),
            metadata={"expected_type": "food", "cal_range": (90, 180)},
            evaluators=(CaloriesInRange(),),
        ),
        Case(
            name="snickers",
            inputs=ProcessNoteRequest(text="Snickers bar 52g"),
            metadata={"expected_type": "food", "cal_range": (240, 295)},
            evaluators=(CaloriesInRange(),),
        ),
    ],
    evaluators=[TypeCorrect(), HasReasoning()],
)

# ── Workout dataset ────────────────────────────────────────────────────────────

workout_dataset: Dataset[ProcessNoteRequest, NutriResponse, dict] = Dataset(
    name="workout",
    cases=[
        Case(
            name="run-30min-easy",
            inputs=ProcessNoteRequest(text="30 min easy run"),
            metadata={"expected_type": "workout", "expected_method": "met"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
        Case(
            name="run-45min-zone2",
            inputs=ProcessNoteRequest(text="45 min zone 2 run"),
            metadata={"expected_type": "workout", "expected_method": "met"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
        Case(
            name="run-30min-hr155",
            inputs=ProcessNoteRequest(text="30 min run average heart rate 155"),
            metadata={"expected_type": "workout", "expected_method": "hr"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
        Case(
            name="gym-1hr",
            inputs=ProcessNoteRequest(text="1 hour gym weight training moderate intensity"),
            metadata={"expected_type": "workout"},
        ),
        Case(
            name="bench-sets",
            inputs=ProcessNoteRequest(text="5 sets of 5 reps bench press 80kg"),
            metadata={"expected_type": "workout", "expected_method": "volume"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
        Case(
            name="run-with-weight",
            inputs=ProcessNoteRequest(text="45 min zone 2 run", user_weight_kg=75.0),
            metadata={"expected_type": "workout", "expected_method": "met"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
        Case(
            name="run-hr-with-profile",
            inputs=ProcessNoteRequest(
                text="30 min run HR 155",
                user_weight_kg=72.0,
                user_age=35,
                user_sex="male",
            ),
            metadata={"expected_type": "workout", "expected_method": "hr"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
        Case(
            name="deadlift-sets",
            inputs=ProcessNoteRequest(text="4 sets of 3 reps deadlift 120kg"),
            metadata={"expected_type": "workout", "expected_method": "volume"},
            evaluators=(WorkoutMethodCorrect(),),
        ),
    ],
    evaluators=[TypeCorrect(), WorkoutRangeValid(), HasReasoning()],
)

# ── Water dataset ──────────────────────────────────────────────────────────────

water_dataset: Dataset[ProcessNoteRequest, NutriResponse, dict] = Dataset(
    name="water",
    cases=[
        Case(
            name="water-500ml",
            inputs=ProcessNoteRequest(text="500ml water"),
            metadata={"expected_type": "water", "ml_range": (450, 550)},
            evaluators=(WaterMlInRange(),),
        ),
        Case(
            name="water-1litre",
            inputs=ProcessNoteRequest(text="1 litre of water"),
            metadata={"expected_type": "water", "ml_range": (900, 1100)},
            evaluators=(WaterMlInRange(),),
        ),
        Case(
            name="water-2glasses",
            inputs=ProcessNoteRequest(text="2 glasses of water"),
            metadata={"expected_type": "water", "ml_range": (400, 700)},
            evaluators=(WaterMlInRange(),),
        ),
        Case(
            name="water-bottle",
            inputs=ProcessNoteRequest(text="water bottle 600ml"),
            metadata={"expected_type": "water", "ml_range": (550, 650)},
            evaluators=(WaterMlInRange(),),
        ),
        Case(
            name="sparkling-330ml",
            inputs=ProcessNoteRequest(text="330ml sparkling water"),
            metadata={"expected_type": "water", "ml_range": (300, 370)},
            evaluators=(WaterMlInRange(),),
        ),
    ],
    evaluators=[TypeCorrect(), HasReasoning()],
)
