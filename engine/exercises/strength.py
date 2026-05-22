from __future__ import annotations

from engine.exercises.models import BucketDistribution, ExerciseBaseModel
from engine.exercises.registry import register

# ---------------------------------------------------------------------------
# Romanian Deadlift
# ---------------------------------------------------------------------------
# Posterior chain dominant: hamstrings and glutes under maximum stretch load.
# The hallmark movement for high eccentric posterior coefficient — the athlete
# controls a significant load through a long hamstring lengthening range.
# Proximal hamstring tendon under stretch → elevated tendon coefficient.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="romanian_deadlift",
    display_name="Romanian Deadlift",
    aliases=["romanian deadlift", "rdl", "RDL", "stiff leg deadlift"],
    bucket_distribution=BucketDistribution(
        posterior=0.75,
        upper_back=0.10,
        quad_knee=0.10,
        cns=0.05,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Strong eccentric stretch phase — hallmark of RDL mechanics
        "posterior": 1.5,
        # Isometric erector hold during hinge — moderate eccentric
        "upper_back": 1.1,
    },
    tendon_coefficient=0.65,   # Proximal hamstring tendon under prolonged stretch
    cns_demand="high",         # Heavy bilateral compound with maximal posterior load
    load_type="weight",
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Conventional Deadlift
# ---------------------------------------------------------------------------
# Posterior dominant with significant quad drive off the floor.
# Lower eccentric coefficient than RDL — less isolated hamstring stretch,
# more hip/quad mix through the range of motion.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="conventional_deadlift",
    display_name="Conventional Deadlift",
    aliases=["deadlift", "conventional deadlift", "barbell deadlift"],
    bucket_distribution=BucketDistribution(
        posterior=0.65,
        quad_knee=0.20,
        upper_back=0.10,
        cns=0.05,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Lowering under heavy load — high but less isolated than RDL
        "posterior": 1.4,
        # Quad deceleration on descent
        "quad_knee": 1.2,
        # Erector/lat isometric hold
        "upper_back": 1.1,
    },
    tendon_coefficient=0.60,   # Distributed load — no single tendon concentration
    cns_demand="high",         # Maximal bilateral compound, highest systemic demand
    load_type="weight",
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Barbell Squat
# ---------------------------------------------------------------------------
# Quad/knee dominant with posterior contribution from glutes and hamstrings.
# Deep knee flexion under axial load → elevated tendon and eccentric coefficients.
# High CNS demand: bilateral heavy compound with spinal loading.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="squat_barbell",
    display_name="Barbell Squat",
    aliases=["barbell squat", "squat", "back squat", "high bar squat", "low bar squat"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.65,
        posterior=0.25,
        upper_back=0.05,
        cns=0.05,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Descent under heavy axial load — strong quad eccentric
        "quad_knee": 1.3,
        # Glute/hamstring deceleration in the hole
        "posterior": 1.2,
    },
    tendon_coefficient=0.65,   # Deep knee flexion under heavy barbell load
    cns_demand="high",         # Heavy bilateral compound with spinal load
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Goblet Squat
# ---------------------------------------------------------------------------
# Same quad/posterior split as barbell squat but with lighter load and
# more upright torso. Lower CNS demand — commonly used for volume or technique.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="squat_goblet",
    display_name="Goblet Squat",
    aliases=["goblet squat", "dumbbell squat", "kb squat", "kettlebell squat"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.70,
        posterior=0.20,
        upper_front=0.05,
        cns=0.05,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # Controlled descent — same mechanics, lower absolute load
        "quad_knee": 1.3,
        # Glute deceleration — moderate, load is lighter
        "posterior": 1.2,
    },
    tendon_coefficient=0.65,   # Knee flexion under load — slightly less than barbell squat
    cns_demand="medium",       # Submaximal, accessible load, often higher rep
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Barbell Lunge
# ---------------------------------------------------------------------------
# Unilateral quad/knee dominant. Each rep the trail leg descends under
# barbell load — high per-limb eccentric demand. Posterior contribution
# from glute/hamstring deceleration on the working leg.
# Elevated tendon stress: unilateral knee flexion under external load.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="lunge_barbell",
    display_name="Barbell Lunge",
    aliases=["barbell lunge", "lunge", "walking lunge barbell"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.60,
        posterior=0.30,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Unilateral descent under barbell — high eccentric per limb
        "quad_knee": 1.4,
        # Glute/hamstring deceleration at bottom
        "posterior": 1.3,
    },
    tendon_coefficient=0.70,   # Unilateral knee flexion under barbell load
    cns_demand="medium",       # Demanding but submaximal; balance adds coordination cost
    load_type="weight",
    unilateral=True,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Dumbbell Lunge
# ---------------------------------------------------------------------------
# Same mechanics as barbell lunge; dumbbells shift load to grip/shoulders
# slightly and allow greater torso freedom. Eccentric and tendon coefficients
# are identical — unilateral descent mechanics are the same.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="lunge_dumbbell",
    display_name="Dumbbell Lunge",
    aliases=["dumbbell lunge", "db lunge", "walking lunge", "walking lunge dumbbell"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.60,
        posterior=0.30,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Unilateral descent — identical mechanics to barbell lunge
        "quad_knee": 1.4,
        "posterior": 1.3,
    },
    tendon_coefficient=0.70,   # Same unilateral knee demand as barbell variant
    cns_demand="medium",
    load_type="weight",
    unilateral=True,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Bulgarian Split Squat
# ---------------------------------------------------------------------------
# Unilateral split squat with strong quad/knee demand and meaningful glute
# contribution. Commonly logged as BSS; external load may be dumbbells,
# kettlebells, barbell, or bodyweight.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="bulgarian_split_squat",
    display_name="Bulgarian Split Squat",
    aliases=[
        "bulgarian split squat",
        "bss",
        "rear foot elevated split squat",
        "rfess",
        "split squat",
        "db bulgarian split squat",
        "dumbbell bulgarian split squat",
    ],
    bucket_distribution=BucketDistribution(
        quad_knee=0.62,
        posterior=0.28,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        "quad_knee": 1.4,
        "posterior": 1.25,
    },
    tendon_coefficient=0.70,
    cns_demand="medium",
    load_type="weight",
    unilateral=True,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Nordic Curl
# ---------------------------------------------------------------------------
# The entire movement IS the eccentric phase — hamstrings work maximally
# to resist body falling forward under gravity. No appreciable concentric
# contribution on the lowering; athlete uses arms to return.
# Highest eccentric coefficient in the registry.
# Extreme proximal hamstring tendon stress → highest tendon coefficient.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="nordic_curl",
    display_name="Nordic Curl",
    aliases=["nordic curl", "nordic hamstring curl", "nordic hamstring", "glute-ham raise"],
    bucket_distribution=BucketDistribution(
        posterior=0.85,
        quad_knee=0.10,
        cns=0.05,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Pure eccentric movement — highest coefficient in registry
        "posterior": 1.6,
    },
    tendon_coefficient=0.75,   # Extreme proximal hamstring/biceps femoris tendon load
    cns_demand="high",         # Maximal eccentric effort taxes CNS significantly
    load_type="bodyweight",
    bodyweight_fraction=1.0,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Hip Thrust
# ---------------------------------------------------------------------------
# Posterior dominant: glutes and hamstrings drive hip extension under load.
# Strong eccentric on the lowering phase — glutes lengthen under barbell.
# Lower tendon stress than RDL: load path doesn't isolate proximal tendon.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="hip_thrust",
    display_name="Hip Thrust",
    aliases=["hip thrust", "barbell hip thrust", "glute bridge barbell"],
    bucket_distribution=BucketDistribution(
        posterior=0.80,
        quad_knee=0.10,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Glute lengthening under barbell as hips descend
        "posterior": 1.5,
    },
    tendon_coefficient=0.60,   # Load is on muscle belly, not tendon terminus
    cns_demand="medium",       # Heavy but supported; less systemic demand than deadlift
    load_type="weight",
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Good Morning
# ---------------------------------------------------------------------------
# Posterior chain loaded hip hinge — hamstrings and erectors under stretch.
# Similar eccentric coefficient to RDL: strong hamstring lengthening arc.
# Upper back works isometrically to hold the bar position throughout.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="good_morning",
    display_name="Good Morning",
    aliases=["good morning", "barbell good morning"],
    bucket_distribution=BucketDistribution(
        posterior=0.80,
        upper_back=0.15,
        cns=0.05,
        quad_knee=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Forward lean lengthens hamstrings under load — strong eccentric
        "posterior": 1.5,
        # Erector hold — isometric with some eccentric as trunk flexes
        "upper_back": 1.2,
    },
    tendon_coefficient=0.65,   # Hamstring and erector tendon load under hinge
    cns_demand="medium",       # Heavy compound but lower systemic demand than deadlift
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Kettlebell Swing
# ---------------------------------------------------------------------------
# Ballistic hip hinge. Posterior chain drives the bell; upper back and CNS
# stabilize the pattern. Eccentric demand comes from controlling the downswing.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="kettlebell_swing",
    display_name="Kettlebell Swing",
    aliases=["kettlebell swing", "kb swing", "russian swing", "american swing"],
    bucket_distribution=BucketDistribution(
        posterior=0.65,
        upper_back=0.15,
        cns=0.15,
        quad_knee=0.05,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        "posterior": 1.3,
        "upper_back": 1.0,
    },
    tendon_coefficient=0.62,
    cns_demand="medium",
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Pull-Up
# ---------------------------------------------------------------------------
# Upper back dominant: lats, rhomboids, rear delts drive the vertical pull.
# Bodyweight — full bodyweight fraction. Moderate eccentric on the descent.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="pull_up",
    display_name="Pull-Up",
    aliases=["pull up", "pull-up", "pullup", "pull ups", "pull-ups", "pullups"],
    bucket_distribution=BucketDistribution(
        upper_back=0.70,
        posterior=0.15,
        cns=0.10,
        upper_front=0.05,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Lowering phase under bodyweight — moderate eccentric
        "upper_back": 1.2,
        # Shoulder/scapular deceleration
        "upper_front": 1.0,
    },
    tendon_coefficient=0.60,   # No impact; elbow and shoulder flexors under load
    cns_demand="medium",       # Submaximal; high skill demand but not maximal load
    load_type="bodyweight",
    bodyweight_fraction=1.0,
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Chin-Up
# ---------------------------------------------------------------------------
# Similar to pull-up; supinated grip increases bicep contribution and shifts
# distribution slightly toward upper_front. Eccentric identical.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="chin_up",
    display_name="Chin-Up",
    aliases=["chin up", "chin-up", "chinup", "chin ups", "chin-ups"],
    bucket_distribution=BucketDistribution(
        upper_back=0.65,
        posterior=0.15,
        cns=0.15,
        upper_front=0.05,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Lowering phase — same eccentric as pull-up
        "upper_back": 1.2,
        # Supinated grip: bicep contribution on descent
        "upper_front": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="medium",
    load_type="bodyweight",
    bodyweight_fraction=1.0,
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Bent-Over Row
# ---------------------------------------------------------------------------
# Upper back and lat dominant pull; hinge position taxes posterior isometrically.
# Moderate eccentric: controlled bar descent and maintained hip hinge.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="bent_over_row",
    display_name="Bent-Over Row",
    aliases=["bent over row", "barbell row", "BB row", "bent-over row", "pendlay row"],
    bucket_distribution=BucketDistribution(
        upper_back=0.65,
        posterior=0.25,
        cns=0.10,
        quad_knee=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Bar descent — moderate eccentric on lat/rhomboids
        "upper_back": 1.1,
        # Isometric hinge hold has eccentric erector component
        "posterior": 1.2,
    },
    tendon_coefficient=0.60,
    cns_demand="medium",       # Submaximal strength; posture demand adds complexity
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Overhead Press
# ---------------------------------------------------------------------------
# Upper front dominant: deltoids and triceps drive the vertical press.
# Low eccentric coefficient: controlled descent is the main eccentric demand.
# Upper back stabilises the shoulder girdle throughout.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="overhead_press",
    display_name="Overhead Press",
    aliases=["overhead press", "OHP", "shoulder press", "military press", "strict press"],
    bucket_distribution=BucketDistribution(
        upper_front=0.70,
        upper_back=0.15,
        cns=0.15,
        posterior=0.0,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Bar descent to shoulders — low eccentric range
        "upper_front": 1.0,
        # Scapular stabilisers under load during descent
        "upper_back": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="medium",       # Moderate load, vertical pressing pattern
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Bench Press
# ---------------------------------------------------------------------------
# Upper front dominant: chest, triceps, anterior deltoid.
# Moderate eccentric: stretch-shortening on chest at the bottom.
# Low Hyrox relevance — horizontal push has limited direct transfer.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="bench_press",
    display_name="Bench Press",
    aliases=[
        "bench press",
        "barbell bench press",
        "flat bench",
        "chest press",
        "incline bench",
        "incline bench press",
        "incline db bench",
        "incline dumbbell bench press",
    ],
    bucket_distribution=BucketDistribution(
        upper_front=0.80,
        upper_back=0.10,
        cns=0.10,
        posterior=0.0,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Chest stretch at bottom — moderate eccentric
        "upper_front": 1.1,
        # Scapular retractors under load
        "upper_back": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="medium",
    load_type="weight",
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Push-Up
# ---------------------------------------------------------------------------
# Bodyweight horizontal press. Upper-front dominant with core and shoulder
# stabilisation. Hyphenated and plural forms are common in notes.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="push_up",
    display_name="Push-Up",
    aliases=["push up", "push-up", "pushup", "push ups", "push-ups", "pushups"],
    bucket_distribution=BucketDistribution(
        upper_front=0.70,
        cns=0.15,
        posterior=0.10,
        upper_back=0.05,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        "upper_front": 1.1,
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="low",
    load_type="bodyweight",
    bodyweight_fraction=0.65,
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Burpee
# ---------------------------------------------------------------------------
# Full-body bodyweight conditioning movement without the Hyrox broad-jump
# distance component. Repeated floor contacts load upper-front, quad, CNS, and
# posterior buckets.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="burpee",
    display_name="Burpee",
    aliases=["burpee", "burpees", "standard burpee"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.40,
        upper_front=0.30,
        cns=0.20,
        posterior=0.10,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        "quad_knee": 1.3,
        "upper_front": 1.1,
        "posterior": 1.1,
        "cns": 1.0,
    },
    tendon_coefficient=0.68,
    cns_demand="medium",
    load_type="bodyweight",
    bodyweight_fraction=1.0,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Dumbbell Row
# ---------------------------------------------------------------------------
# Unilateral upper back pull, supported by bench. Lower systemic demand than
# barbell row — one limb, supported torso. Similar eccentric coefficient
# but lower absolute load per set.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="dumbbell_row",
    display_name="Dumbbell Row",
    aliases=["dumbbell row", "db row", "one arm row", "single arm row", "single-arm dumbbell row"],
    bucket_distribution=BucketDistribution(
        upper_back=0.70,
        posterior=0.20,
        cns=0.10,
        quad_knee=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Lowering the dumbbell — moderate eccentric
        "upper_back": 1.1,
        # Supported hinge — low eccentric demand
        "posterior": 1.1,
    },
    tendon_coefficient=0.60,
    cns_demand="medium",
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Face Pull
# ---------------------------------------------------------------------------
# Rear delt, external rotators, and mid-trap isolation via cable.
# Low eccentric: cable provides smooth resistance through full range.
# Low CNS and Hyrox relevance — prehab/shoulder health movement.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="face_pull",
    display_name="Face Pull",
    aliases=["face pull", "cable face pull", "face pulls"],
    bucket_distribution=BucketDistribution(
        upper_back=0.80,
        cns=0.10,
        upper_front=0.10,
        posterior=0.0,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Cable return — low eccentric, assisted by cable tension
        "upper_back": 1.1,
    },
    tendon_coefficient=0.60,
    cns_demand="low",          # Light isolation; minimal systemic demand
    load_type="weight",
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Cable Row
# ---------------------------------------------------------------------------
# Seated upper back pull via cable. Concentric-biased compared to barbell row
# — cable provides constant tension but no additional eccentric stretch.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="cable_row",
    display_name="Cable Row",
    aliases=["cable row", "seated cable row", "low cable row", "seated row"],
    bucket_distribution=BucketDistribution(
        upper_back=0.70,
        posterior=0.15,
        cns=0.10,
        upper_front=0.05,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Cable-assisted return — lower eccentric than free weight row
        "upper_back": 1.1,
        # Mild trunk deceleration
        "posterior": 1.1,
    },
    tendon_coefficient=0.60,
    cns_demand="low",          # Seated, supported, moderate load
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Lat Pulldown
# ---------------------------------------------------------------------------
# Vertical pull like pull-up but machine-assisted. Lower eccentric than pull-up
# — cable provides partial assistance on the return (no full bodyweight lowering).
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="lat_pulldown",
    display_name="Lat Pulldown",
    aliases=["lat pulldown", "lat pull down", "lat pull-down", "cable lat pulldown"],
    bucket_distribution=BucketDistribution(
        upper_back=0.75,
        posterior=0.15,
        cns=0.10,
        quad_knee=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Cable-assisted return — moderate eccentric, less than pull-up
        "upper_back": 1.1,
    },
    tendon_coefficient=0.60,
    cns_demand="low",          # Machine-assisted; no bodyweight control required
    load_type="weight",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Leg Press
# ---------------------------------------------------------------------------
# Machine-guided bilateral quad dominant. Lower eccentric and tendon demand
# than free squat: machine dictates path, no spinal loading, no balance demand.
# High knee flexion under load still stresses patellar tendon.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="leg_press",
    display_name="Leg Press",
    aliases=["leg press", "machine leg press", "45 degree leg press"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.85,
        posterior=0.10,
        cns=0.05,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Machine-guided descent — lower eccentric than squat (path is fixed)
        "quad_knee": 1.2,
    },
    tendon_coefficient=0.65,   # High knee flexion angle under load
    cns_demand="medium",       # Heavy load but machine-assisted, no balance
    load_type="weight",
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Leg Curl
# ---------------------------------------------------------------------------
# Hamstring isolation: machine flexes knee under load.
# Moderate-high eccentric as hamstrings lengthen on the return.
# Elevated tendon coefficient: proximal hamstring tendon under stretch load.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="leg_curl",
    display_name="Leg Curl",
    aliases=["leg curl", "hamstring curl", "lying leg curl", "seated leg curl"],
    bucket_distribution=BucketDistribution(
        posterior=0.85,
        quad_knee=0.10,
        cns=0.05,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Hamstring lengthening under machine load
        "posterior": 1.4,
    },
    tendon_coefficient=0.65,   # Proximal hamstring tendon under eccentric stretch
    cns_demand="low",          # Isolation machine — minimal systemic demand
    load_type="weight",
    hyrox_relevance="medium",  # Hamstring strength supports running and hinge patterns
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Leg Extension
# ---------------------------------------------------------------------------
# Quad isolation: machine extends knee under load.
# Moderate eccentric on return as quads lengthen from full extension.
# Elevated patellar tendon stress: knee extension under load.
# Low CNS demand and Hyrox relevance — isolation machine.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="leg_extension",
    display_name="Leg Extension",
    aliases=["leg extension", "knee extension", "machine leg extension"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.90,
        cns=0.10,
        posterior=0.0,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Quad lengthening from extended to flexed — moderate eccentric
        "quad_knee": 1.3,
    },
    tendon_coefficient=0.65,   # Patellar tendon under extension load
    cns_demand="low",          # Seated isolation — no systemic demand
    load_type="weight",
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Calf Raise
# ---------------------------------------------------------------------------
# Soleus and gastrocnemius — posterior lower leg.
# The eccentric heel-drop phase places the Achilles tendon under significant
# stretch load, especially in single-leg or loaded variations.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="calf_raise",
    display_name="Calf Raise",
    aliases=["calf raise", "standing calf raise", "seated calf raise", "calf raises"],
    bucket_distribution=BucketDistribution(
        posterior=0.85,
        cns=0.15,
        quad_knee=0.0,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Heel drop — strong eccentric on soleus/gastrocnemius
        "posterior": 1.3,
    },
    tendon_coefficient=0.75,   # Achilles tendon under eccentric stretch load
    cns_demand="low",          # Low systemic demand — calf isolation
    load_type="weight",
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Plank
# ---------------------------------------------------------------------------
# Isometric full-body brace: anterior core, glutes, quads, and posterior
# erectors all fire statically. No eccentric phase — pure static contraction.
# Core stability transfers to every Hyrox event → medium relevance.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="plank",
    display_name="Plank",
    aliases=["plank", "front plank", "prone plank"],
    bucket_distribution=BucketDistribution(
        cns=0.50,
        posterior=0.25,
        upper_front=0.15,
        quad_knee=0.10,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # All isometric — no eccentric loading in any bucket
        "cns": 1.0,
        "posterior": 1.0,
        "upper_front": 1.0,
    },
    tendon_coefficient=0.60,   # Static hold — no dynamic tendon loading
    cns_demand="low",          # Low-load isometric; fatigue is local, not systemic
    load_type="time",
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Dead Bug
# ---------------------------------------------------------------------------
# Supine anti-extension core: lumbar spine braced while limbs move.
# Primarily CNS coordination and anterior core — very low absolute load.
# All contraction is isometric; no meaningful eccentric component.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="dead_bug",
    display_name="Dead Bug",
    aliases=["dead bug", "dead-bug"],
    bucket_distribution=BucketDistribution(
        cns=0.55,
        posterior=0.25,
        upper_front=0.10,
        quad_knee=0.10,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # Isometric throughout — no eccentric loading
        "cns": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="low",          # Low load, coordination-focused
    load_type="bodyweight",
    bodyweight_fraction=0.0,   # Supine; effective bodyweight load is negligible
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Pallof Press
# ---------------------------------------------------------------------------
# Anti-rotation core: cable resists rotation at the trunk.
# Isometric hold at extension — no eccentric phase.
# CNS coordination and lateral core (obliques, QL) are the primary demand.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="pallof_press",
    display_name="Pallof Press",
    aliases=["pallof press", "anti-rotation press", "cable pallof press"],
    bucket_distribution=BucketDistribution(
        cns=0.70,
        upper_front=0.15,
        posterior=0.10,
        quad_knee=0.05,
        upper_back=0.0,
    ),
    eccentric_coefficients={
        # Isometric anti-rotation — no eccentric loading
        "cns": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="low",          # Light cable load, static contraction
    load_type="weight",
    hyrox_relevance="low",
    hyrox_station=None,
))
