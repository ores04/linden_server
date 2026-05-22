import pytest
import engine.exercises.hyrox
import engine.exercises.strength
import engine.exercises.cardio
from engine.exercises.models import BucketDistribution, ExerciseBaseModel
from engine.exercises.registry import lookup, fuzzy_match, all_exercises, register


def test_lookup_rdl():
    assert lookup("romanian_deadlift") is not None


def test_lookup_missing():
    assert lookup("does_not_exist") is None


def test_fuzzy_match_alias():
    result = fuzzy_match("rdl")
    assert result is not None
    assert result.exercise_id == "romanian_deadlift"


def test_fuzzy_match_case_insensitive():
    result = fuzzy_match("RDL")
    assert result is not None
    assert result.exercise_id == "romanian_deadlift"


def test_fuzzy_match_partial():
    result = fuzzy_match("romanian")
    assert result is not None
    assert result.exercise_id == "romanian_deadlift"


def test_all_distributions_sum_to_one():
    for exercise in all_exercises():
        dist = exercise.bucket_distribution
        total = dist.posterior + dist.quad_knee + dist.upper_front + dist.upper_back + dist.cns
        assert total == pytest.approx(1.0, abs=0.01), (
            f"{exercise.exercise_id} distribution sums to {total}"
        )


def test_hyrox_exercises_registered():
    assert lookup("ski_erg") is not None
    assert lookup("sled_push") is not None
    assert lookup("wall_ball") is not None


@pytest.mark.parametrize(
    ("name", "exercise_id"),
    [
        ("BSS", "bulgarian_split_squat"),
        ("DB row", "dumbbell_row"),
        ("kettlebell swing", "kettlebell_swing"),
        ("push-up", "push_up"),
        ("assault bike", "assault_bike"),
        ("burpee", "burpee"),
        ("incline bench", "bench_press"),
        ("dead bug", "dead_bug"),
    ],
)
def test_common_exercise_aliases_match(name, exercise_id):
    result = fuzzy_match(name)
    assert result is not None
    assert result.exercise_id == exercise_id


def test_no_duplicate_registration():
    with pytest.raises(ValueError):
        register(ExerciseBaseModel(
            exercise_id="romanian_deadlift",
            display_name="Duplicate RDL",
            aliases=[],
            bucket_distribution=BucketDistribution(
                posterior=0.75, upper_back=0.10, quad_knee=0.10,
                cns=0.05, upper_front=0.0,
            ),
            eccentric_coefficients={"posterior": 1.5},
            tendon_coefficient=0.65,
            cns_demand="high",
            load_type="weight",
        ))
