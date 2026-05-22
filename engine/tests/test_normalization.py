import pytest

from engine.scoring.models import BucketScores
from engine.scoring.normalization import (
    normalize_bucket_load,
    normalize_bucket_scores,
    readiness_from_bucket_scores,
)


def test_normalize_bucket_load_small_value():
    assert normalize_bucket_load("posterior", 25.0) == pytest.approx(1.0)


def test_normalize_bucket_load_normal_strength_value():
    assert normalize_bucket_load("quad_knee", 1250.0) == pytest.approx(50.0)


def test_normalize_bucket_load_clamps_large_value():
    assert normalize_bucket_load("upper_front", 10000.0) == pytest.approx(100.0)


def test_normalize_bucket_scores_preserves_bucket_names_and_bounds():
    scores = normalize_bucket_scores(
        BucketScores(
            posterior=1250.0,
            quad_knee=5000.0,
            upper_front=180.0,
            upper_back=0.0,
            cns=600.0,
        )
    )

    assert scores.posterior == pytest.approx(50.0)
    assert scores.quad_knee == pytest.approx(100.0)
    assert scores.upper_front == pytest.approx(10.0)
    assert scores.upper_back == pytest.approx(0.0)
    assert scores.cns == pytest.approx(50.0)


def test_readiness_uses_normalized_frontend_safe_load():
    scores = BucketScores(
        posterior=20.0,
        quad_knee=30.0,
        upper_front=0.0,
        upper_back=10.0,
        cns=15.0,
    )

    assert readiness_from_bucket_scores(scores) == pytest.approx(85.0)
