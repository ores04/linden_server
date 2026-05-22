import pytest
from engine.scoring.intensity import (
    estimate_1rm,
    intensity_modifier,
    adjusted_load_for_intensity,
    rpe_load_modifier,
)
from engine.exercises.registry import lookup
from engine.scoring.load import calculate_session_load
import engine.exercises.cardio  # noqa: F401
import engine.exercises.strength  # noqa: F401


def test_1rm_epley_basic():
    result = estimate_1rm(100.0, 5)
    assert result == pytest.approx(116.7, abs=0.1)


def test_1rm_rpe_lowers_estimate():
    rm_rpe7 = estimate_1rm(100.0, 5, rpe=7)
    rm_rpe9 = estimate_1rm(100.0, 5, rpe=9)
    assert rm_rpe7 > rm_rpe9


def test_1rm_minimum_is_weight():
    # 0 reps → Epley = weight_kg, result should equal weight_kg
    result = estimate_1rm(100.0, 0)
    assert result == pytest.approx(100.0)


def test_modifier_below_60_is_one():
    assert intensity_modifier(0.5) == pytest.approx(1.0)
    assert intensity_modifier(0.0) == pytest.approx(1.0)
    assert intensity_modifier(0.59) == pytest.approx(1.0)


def test_modifier_at_100_is_max():
    assert intensity_modifier(1.0) == pytest.approx(1.8)


def test_modifier_monotonic():
    assert intensity_modifier(0.7) < intensity_modifier(0.8) < intensity_modifier(0.9)


def test_modifier_clamped_above_100pct():
    assert intensity_modifier(1.5) == pytest.approx(1.8)
    assert intensity_modifier(2.0) == pytest.approx(1.8)


def test_weighted_load_uses_intensity_metadata():
    squat = lookup("squat_barbell")
    assert squat is not None

    load = calculate_session_load(
        exercise=squat,
        sets=5,
        reps=3,
        weight_kg=120.0,
        bodyweight_kg=80.0,
        rpe=9,
    )

    assert load.total_adjusted_load is not None
    assert load.total_adjusted_load > load.total_raw_load
    assert load.relative_intensity is not None
    assert load.intensity_modifier is not None
    assert load.intensity_modifier > 1.0


def test_same_time_work_different_rpe_changes_load():
    bike = lookup("assault_bike")
    assert bike is not None

    easy = calculate_session_load(
        exercise=bike,
        sets=1,
        reps=600,
        weight_kg=0.0,
        rpe=6,
    )
    hard = calculate_session_load(
        exercise=bike,
        sets=1,
        reps=600,
        weight_kg=0.0,
        rpe=10,
    )

    assert rpe_load_modifier(10) == pytest.approx(1.2)
    assert hard.total_adjusted_load == pytest.approx(easy.total_adjusted_load * 1.2)
