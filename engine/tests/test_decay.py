import pytest
from engine.scoring.decay import apply_decay, apply_bucket_decay, DECAY_RATES
from engine.scoring.models import BucketScores


def test_decay_24h_muscle():
    result = apply_decay(100.0, DECAY_RATES["muscle"], 24.0)
    assert result == pytest.approx(65.0, abs=1.0)


def test_decay_0h_unchanged():
    for rate in DECAY_RATES.values():
        assert apply_decay(100.0, rate, 0.0) == pytest.approx(100.0)


def test_decay_is_continuous():
    rate = DECAY_RATES["muscle"]
    half_a = apply_decay(100.0, rate, 12.0)
    half_b = apply_decay(half_a, rate, 12.0)
    full = apply_decay(100.0, rate, 24.0)
    assert half_b == pytest.approx(full, rel=1e-9)


def test_tendon_decays_slower():
    tendon_after = apply_decay(100.0, DECAY_RATES["tendon"], 48.0)
    muscle_after = apply_decay(100.0, DECAY_RATES["muscle"], 48.0)
    assert tendon_after > muscle_after


def test_bucket_decay_returns_new_instance():
    original = BucketScores(posterior=80.0, quad_knee=60.0, upper_front=25.0, upper_back=15.0, cns=50.0)
    decayed = apply_bucket_decay(original, 24.0)
    assert decayed is not original


def test_bucket_decay_reduces_all_scores():
    original = BucketScores(posterior=80.0, quad_knee=60.0, upper_front=25.0, upper_back=15.0, cns=50.0)
    decayed = apply_bucket_decay(original, 24.0)
    assert decayed.posterior < original.posterior
    assert decayed.quad_knee < original.quad_knee
    assert decayed.upper_front < original.upper_front
    assert decayed.upper_back < original.upper_back
    assert decayed.cns < original.cns
