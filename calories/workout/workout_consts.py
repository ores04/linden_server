from __future__ import annotations

# ---------------------------------------------------------------------------
# Load calculation
# ---------------------------------------------------------------------------

# Time-based load: load units per minute of exercise
TIME_LOAD_PER_MINUTE: float = 10.0

# Distance-based load: load units per 100 metres
DISTANCE_LOAD_DIVISOR: float = 100.0

# Tendon load as a fraction of muscle load
TENDON_LOAD_FRACTION: float = 0.6

# ---------------------------------------------------------------------------
# CNS modifier
# ---------------------------------------------------------------------------

CNS_MODIFIER_BASE: float = 1.0
CNS_MODIFIER_CAP: float = 1.5

# RPE at or above this value counts as "high"
CNS_HIGH_RPE_THRESHOLD: float = 8.0
# Maximum number of high-RPE exercises that contribute to the modifier
CNS_HIGH_RPE_MAX_COUNT: int = 3
# Modifier increment per high-RPE exercise
CNS_HIGH_RPE_INCREMENT: float = 0.1

# Number of compound posterior/quad exercises that triggers an extra increment
CNS_COMPOUND_EXERCISE_THRESHOLD: int = 3
# Modifier increment when compound threshold is exceeded
CNS_COMPOUND_INCREMENT: float = 0.15

# Session-level perceived effort threshold for an extra increment
CNS_SESSION_PE_THRESHOLD: float = 8.0
# Modifier increment when session PE meets the threshold
CNS_SESSION_PE_INCREMENT: float = 0.1

# ---------------------------------------------------------------------------
# Exercise bucket lookup
# Maps canonical exercise name → bucket and eccentric coefficient.
# Python post-processing applies this lookup; AI bucket assignments are used
# as fallback only.
# ---------------------------------------------------------------------------

BUCKET_LOOKUP: dict[str, dict[str, object]] = {
    # Posterior chain (eccentric 1.4–1.6)
    "romanian deadlift": {"bucket": "posterior", "eccentric": 1.5},
    "rdl": {"bucket": "posterior", "eccentric": 1.5},
    "deadlift": {"bucket": "posterior", "eccentric": 1.4},
    "good morning": {"bucket": "posterior", "eccentric": 1.5},
    "glute bridge": {"bucket": "posterior", "eccentric": 1.4},
    "hip thrust": {"bucket": "posterior", "eccentric": 1.5},
    "kettlebell swing": {"bucket": "posterior", "eccentric": 1.4},
    "back extension": {"bucket": "posterior", "eccentric": 1.5},
    "nordic curl": {"bucket": "posterior", "eccentric": 1.6},
    # Quad/knee dominant (eccentric 1.2–1.4)
    "squat": {"bucket": "quad_knee", "eccentric": 1.3},
    "front squat": {"bucket": "quad_knee", "eccentric": 1.3},
    "bulgarian split squat": {"bucket": "quad_knee", "eccentric": 1.4},
    "lunge": {"bucket": "quad_knee", "eccentric": 1.3},
    "leg press": {"bucket": "quad_knee", "eccentric": 1.2},
    "step up": {"bucket": "quad_knee", "eccentric": 1.3},
    "sled push": {"bucket": "quad_knee", "eccentric": 1.2},
    "wall ball": {"bucket": "quad_knee", "eccentric": 1.2},
    "burpee broad jump": {"bucket": "quad_knee", "eccentric": 1.2},
    "sandbag lunge": {"bucket": "quad_knee", "eccentric": 1.3},
    # Upper pull / back (eccentric 1.1–1.2)
    "pull up": {"bucket": "upper_back", "eccentric": 1.2},
    "pull-up": {"bucket": "upper_back", "eccentric": 1.2},
    "chin up": {"bucket": "upper_back", "eccentric": 1.2},
    "chin-up": {"bucket": "upper_back", "eccentric": 1.2},
    "row": {"bucket": "upper_back", "eccentric": 1.1},
    "lat pulldown": {"bucket": "upper_back", "eccentric": 1.1},
    "skierg": {"bucket": "upper_back", "eccentric": 1.0},
    "ski erg": {"bucket": "upper_back", "eccentric": 1.0},
    # Upper push / front (eccentric 1.0–1.1)
    "bench press": {"bucket": "upper_front", "eccentric": 1.1},
    "overhead press": {"bucket": "upper_front", "eccentric": 1.0},
    "push up": {"bucket": "upper_front", "eccentric": 1.0},
    "push-up": {"bucket": "upper_front", "eccentric": 1.0},
    "dip": {"bucket": "upper_front", "eccentric": 1.1},
    # CNS/full body (eccentric 1.0)
    "clean": {"bucket": "cns", "eccentric": 1.0},
    "snatch": {"bucket": "cns", "eccentric": 1.0},
    "thruster": {"bucket": "cns", "eccentric": 1.0},
    "farmers carry": {"bucket": "cns", "eccentric": 1.0},
    "farmer's carry": {"bucket": "cns", "eccentric": 1.0},
    "sled pull": {"bucket": "cns", "eccentric": 1.0},
    "rowing machine": {"bucket": "cns", "eccentric": 1.0},
    "assault bike": {"bucket": "cns", "eccentric": 1.0},
}
