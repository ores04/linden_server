from __future__ import annotations

from engine.exercises.models import BucketDistribution, ExerciseBaseModel
from engine.exercises.registry import register

# ---------------------------------------------------------------------------
# Ski Erg
# ---------------------------------------------------------------------------
# Lat/rhomboid pull dominates (upper_back); hip hinge adds posterior volume.
# Stroke is concentric-dominant — no meaningful eccentric loading phase.
# Tendon stress is low: no impact, no heavy knee flexion.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="ski_erg",
    display_name="Ski Erg",
    aliases=["ski erg", "skierg", "ski-erg", "ski ergometer"],
    bucket_distribution=BucketDistribution(
        upper_back=0.50,
        posterior=0.35,
        cns=0.10,
        quad_knee=0.05,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Concentric lat pull — minimal eccentric return phase
        "upper_back": 1.0,
        # Hip hinge extension — concentric drive, low eccentric
        "posterior": 1.1,
    },
    tendon_coefficient=0.60,   # No impact, no heavy knee load
    cns_demand="medium",       # Submaximal sustained effort, mixed intensity
    load_type="time",
    cardiac_primary=False,
    hyrox_relevance="high",
    hyrox_station="ski_erg",
))

# ---------------------------------------------------------------------------
# Sled Push
# ---------------------------------------------------------------------------
# Pure horizontal push — almost entirely quad/knee drive.
# No eccentric deceleration phase; the sled provides no return force.
# Knee extensors under high compressive load → elevated tendon coefficient.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="sled_push",
    display_name="Sled Push",
    aliases=["sled push"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.80,
        cns=0.15,
        upper_front=0.05,
        posterior=0.0,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # Purely concentric push — sled resists but provides no eccentric return
        "quad_knee": 1.0,
        # Arms/trunk drive — isometric stabilisation only
        "upper_front": 1.0,
    },
    tendon_coefficient=0.70,   # High compressive load on patellar/quad tendon
    cns_demand="high",         # Maximal effort, heavily loaded bilateral drive
    load_type="distance",
    hyrox_relevance="high",
    hyrox_station="sled_push",
))

# ---------------------------------------------------------------------------
# Sled Pull
# ---------------------------------------------------------------------------
# Rope or strap pull — posterior chain (hip extension, hamstrings) leads.
# Concentric pull throughout; no eccentric return load against the athlete.
# Significant posterior volume despite low eccentric coefficient.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="sled_pull",
    display_name="Sled Pull",
    aliases=["sled pull"],
    bucket_distribution=BucketDistribution(
        posterior=0.55,
        upper_back=0.25,
        cns=0.15,
        quad_knee=0.05,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Concentric hip extension pull — no eccentric loading
        "posterior": 1.0,
        # Row/pull-through arm action — concentric dominant
        "upper_back": 1.0,
    },
    tendon_coefficient=0.60,   # Low impact, no knee flexion under load
    cns_demand="high",         # Loaded carry/pull, maximal sustained effort
    load_type="distance",
    hyrox_relevance="high",
    hyrox_station="sled_pull",
))

# ---------------------------------------------------------------------------
# Farmers Carry
# ---------------------------------------------------------------------------
# Full-body isometric — grip, core brace, and postural anti-lateral-flexion.
# CNS demand high: bilateral heavy load carried for distance taxes grip,
# core, and sympathetic drive even though limb movement is minimal.
# No eccentric loading across any bucket — all stabilisation.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="farmers_carry",
    display_name="Farmers Carry",
    aliases=["farmers carry", "farmer's carry", "farmer carry", "farmers walk"],
    bucket_distribution=BucketDistribution(
        cns=0.60,
        posterior=0.20,
        quad_knee=0.10,
        upper_back=0.10,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Isometric grip/core — no eccentric phase
        "cns": 1.0,
        # Postural erector load — static, no eccentric
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,   # Low impact — walking pace, no sudden loads
    cns_demand="high",         # Grip, core, postural demand at heavy load
    load_type="distance",
    hyrox_relevance="high",
    hyrox_station="farmers_carry",
))

# ---------------------------------------------------------------------------
# Wall Ball
# ---------------------------------------------------------------------------
# Squat-to-throw: quad/knee dominant on the squat phase; upper_front on the throw.
# Moderate eccentric on catch and squat descent — athlete decelerates the ball
# and absorbs load at the bottom of each rep.
# Repeated knee flexion under load elevates tendon coefficient slightly.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="wall_ball",
    display_name="Wall Ball",
    aliases=["wall ball", "wall balls", "wall ball shot"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.65,
        upper_front=0.20,
        posterior=0.10,
        cns=0.05,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # Squat descent with ball deceleration — moderate eccentric
        "quad_knee": 1.3,
        # Catch and decelerate ball overhead — low eccentric
        "upper_front": 1.0,
        # Hip/glute contribution on drive — low eccentric
        "posterior": 1.1,
    },
    tendon_coefficient=0.65,   # Repeated knee flexion under external load
    cns_demand="medium",       # Submaximal, high-rep, rhythmic
    load_type="weight",
    hyrox_relevance="high",
    hyrox_station="wall_balls",
))

# ---------------------------------------------------------------------------
# Rowing Machine (Erg)
# ---------------------------------------------------------------------------
# Posterior chain and upper back via the drive and pull phases.
# The stroke is concentric-dominant — legs drive, arms pull.
# Eccentric return is against minimal resistance (damper setting).
# cardiac_primary: sustained aerobic demand is the primary training stimulus.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="rowing_machine",
    display_name="Rowing Machine",
    aliases=["rowing machine", "rowing", "erg", "row", "rower", "indoor rowing"],
    bucket_distribution=BucketDistribution(
        posterior=0.40,
        upper_back=0.35,
        quad_knee=0.15,
        cns=0.10,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Leg drive is concentric; recovery is unloaded return
        "posterior": 1.0,
        # Pull phase is concentric; recovery is unloaded return
        "upper_back": 1.0,
        # Leg compression on recovery — very low eccentric
        "quad_knee": 1.0,
    },
    tendon_coefficient=0.60,   # No impact, smooth cyclical loading
    cns_demand="medium",       # Sustained aerobic, submaximal intensity
    load_type="distance",
    cardiac_primary=True,
    hyrox_relevance="high",
    hyrox_station="rowing",
))

# ---------------------------------------------------------------------------
# Burpee Broad Jump
# ---------------------------------------------------------------------------
# Full-body plyometric: push-up component (upper_front), squat/jump (quad_knee),
# and landing deceleration (cns/quad). Posterior hip extension contributes on jump.
# Landing impact is the key driver of elevated eccentric and tendon coefficients —
# athlete must decelerate full bodyweight repeatedly.
# cns_demand medium (not high): effort is high but load is bodyweight only.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="burpee_broad_jump",
    display_name="Burpee Broad Jump",
    aliases=["burpee broad jump", "burpees broad jump", "burpee broad jumps"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.45,
        upper_front=0.25,
        cns=0.20,
        posterior=0.10,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # Landing deceleration — elevated eccentric from impact
        "quad_knee": 1.4,
        # Push-up lowering phase — moderate eccentric
        "upper_front": 1.1,
        # Hip landing absorption — moderate eccentric
        "posterior": 1.2,
        # CNS/coordination cost of repeated plyometric effort
        "cns": 1.0,
    },
    tendon_coefficient=0.70,   # Repeated impact loading: patellar and Achilles stress
    cns_demand="medium",       # Plyometric but bodyweight-only load
    load_type="bodyweight",
    bodyweight_fraction=1.0,
    hyrox_relevance="high",
    hyrox_station="burpees_broad_jump",
))

# ---------------------------------------------------------------------------
# Sandbag Lunge
# ---------------------------------------------------------------------------
# Unilateral quad/knee dominant with significant posterior contribution.
# High eccentric on the descending leg — lowering under external load per step.
# Unilateral loading amplifies per-limb eccentric demand.
# Elevated tendon coefficient: heavy knee flexion, unilateral, repeated steps.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="sandbag_lunge",
    display_name="Sandbag Lunge",
    aliases=["sandbag lunge", "sandbag lunges"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.60,
        posterior=0.30,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Lowering phase under sandbag load — high eccentric demand
        "quad_knee": 1.4,
        # Glute/hamstring deceleration — moderate-high eccentric
        "posterior": 1.3,
    },
    tendon_coefficient=0.70,   # Heavy unilateral knee flexion: patellar tendon stress
    cns_demand="medium",       # Submaximal strength, sustained lunge distance
    load_type="weight",
    unilateral=True,
    hyrox_relevance="high",
    hyrox_station="sandbag_lunges",
))

# ---------------------------------------------------------------------------
# Run — Hyrox 1 km Segments
# ---------------------------------------------------------------------------
# The 1 km run legs between stations in a Hyrox race.
# Quad/knee dominant with posterior hip extension contribution.
# Impact loading at race pace produces moderate eccentric demand —
# higher than easy jogging, lower than plyometric landings.
# cardiac_primary: running is the primary cardiovascular stressor in Hyrox.
# Elevated tendon coefficient: Achilles and patellar load from repeated impact.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="run_hyrox",
    display_name="Hyrox Run (1 km)",
    aliases=["1km run", "hyrox run", "hyrox 1km run", "run segment"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.55,
        posterior=0.30,
        cns=0.15,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Impact deceleration per stride at race pace — moderate eccentric
        "quad_knee": 1.2,
        # Hamstring braking phase — moderate eccentric
        "posterior": 1.1,
    },
    tendon_coefficient=0.65,   # Repeated impact: Achilles and patellar load
    cns_demand="medium",       # Sustained aerobic effort, no maximal strength demand
    load_type="distance",
    cardiac_primary=True,
    hyrox_relevance="high",
    hyrox_station="1km_run",
))
