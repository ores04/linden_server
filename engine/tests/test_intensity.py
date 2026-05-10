import pytest
from engine.scoring.intensity import (
    estimate_1rm,
    intensity_modifier,
    adjusted_load_for_intensity,
)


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
