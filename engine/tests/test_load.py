import pytest
import engine.exercises.hyrox
import engine.exercises.strength
import engine.exercises.cardio
from engine.exercises.registry import lookup
from engine.scoring.load import (
    calculate_raw_load,
    calculate_muscle_load,
    calculate_tendon_load,
    distribute_to_buckets,
    calculate_session_load,
)


def test_raw_load_basic():
    result = calculate_raw_load(3, 10, 100.0, "weight")
    assert result == pytest.approx(3000.0)


def test_raw_load_with_bodyweight():
    result = calculate_raw_load(3, 10, 0.0, "weight", bodyweight_kg=80.0, bodyweight_fraction=0.5)
    assert result == pytest.approx(1200.0)


def test_raw_load_unilateral_doubles():
    bilateral = calculate_raw_load(3, 10, 100.0, "weight", unilateral=False)
    unilateral = calculate_raw_load(3, 10, 100.0, "weight", unilateral=True)
    assert unilateral == pytest.approx(bilateral * 2)


def test_distribute_total_equals_raw_load():
    rdl = lookup("romanian_deadlift")
    assert rdl is not None
    raw_load = 1000.0
    buckets = distribute_to_buckets(rdl, raw_load)
    total = sum(b.raw_load for b in buckets)
    assert total == pytest.approx(raw_load, rel=1e-6)


def test_rdl_posterior_dominant():
    rdl = lookup("romanian_deadlift")
    assert rdl is not None
    raw_load = 1000.0
    buckets = distribute_to_buckets(rdl, raw_load)
    posterior = next(b for b in buckets if b.bucket == "posterior")
    assert posterior.raw_load > 0.60 * raw_load


def test_sled_push_quad_dominant():
    sled_push = lookup("sled_push")
    assert sled_push is not None
    raw_load = 1000.0
    buckets = distribute_to_buckets(sled_push, raw_load)
    quad = next(b for b in buckets if b.bucket == "quad_knee")
    assert quad.raw_load > 0.50 * raw_load


def test_farmers_carry_cns_dominant():
    farmers_carry = lookup("farmers_carry")
    assert farmers_carry is not None
    raw_load = 1000.0
    buckets = distribute_to_buckets(farmers_carry, raw_load)
    cns = next(b for b in buckets if b.bucket == "cns")
    assert cns.raw_load > 0.40 * raw_load
