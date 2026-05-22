from __future__ import annotations

from engine.exercises.models import BucketDistribution, ExerciseBaseModel
from engine.exercises.registry import register

# ---------------------------------------------------------------------------
# Running — Easy (Zone 1/2)
# ---------------------------------------------------------------------------
# Low-intensity running: quad/knee dominant (push-off and landing) with
# posterior hip extension. Eccentric demand is low — impact forces at easy
# pace are well within tissue tolerance. Cardiac adaptation is the primary
# training stimulus.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="run_easy",
    display_name="Easy Run",
    aliases=["easy run", "zone 1 run", "zone 2 run", "recovery run", "easy jog"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.50,
        posterior=0.35,
        cns=0.15,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Moderate landing deceleration at easy pace
        "quad_knee": 1.1,
        # Hip extension — low eccentric at slow turnover
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,   # Low impact force at easy pace
    cns_demand="low",          # Steady-state aerobic — minimal CNS cost
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Running — Tempo (Zone 3)
# ---------------------------------------------------------------------------
# Moderate-intensity running at lactate threshold. Same movement pattern
# as easy run but higher ground reaction forces increase eccentric demand.
# CNS cost rises as pace pushes into threshold territory.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="run_tempo",
    display_name="Tempo Run",
    aliases=["tempo run", "zone 3 run", "threshold run", "marathon pace run"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.50,
        posterior=0.35,
        cns=0.15,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Higher ground reaction forces at tempo pace
        "quad_knee": 1.1,
        "posterior": 1.0,
    },
    tendon_coefficient=0.63,   # Moderate increase from higher stride forces
    cns_demand="medium",       # Sustained threshold effort — moderate CNS cost
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Running — Intervals (Zone 4/5)
# ---------------------------------------------------------------------------
# High-intensity running: maximal or near-maximal effort.
# Elevated eccentric coefficients due to significantly higher impact forces
# at speed — ground contact forces can exceed 3× bodyweight at sprint pace.
# Achilles and patellar tendon stress elevated; Hyrox race pace falls here.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="run_interval",
    display_name="Running Intervals",
    aliases=["running intervals", "zone 4 run", "zone 5 run", "sprint intervals", "interval run", "track intervals"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.50,
        posterior=0.35,
        cns=0.15,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Impact loading at high speed — elevated eccentric per instructions
        "quad_knee": 1.3,
        # Hamstring braking force at speed — moderate-high eccentric
        "posterior": 1.1,
    },
    tendon_coefficient=0.65,   # High ground reaction forces stress Achilles/patellar tendons
    cns_demand="high",         # Maximal effort — significant CNS fatigue per interval
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="high",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Cycling — Easy (Zone 1/2)
# ---------------------------------------------------------------------------
# Low-intensity cycling. Quad/knee dominant push through the pedal stroke;
# posterior contributes on the drive phase. Near-zero eccentric: no impact,
# smooth cyclical loading — pedals provide no eccentric return force.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="bike_easy",
    display_name="Easy Bike",
    aliases=["easy bike", "easy cycling", "zone 1 bike", "zone 2 bike", "recovery ride", "easy ride"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.65,
        posterior=0.25,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Cyclical concentric push — no eccentric phase
        "quad_knee": 1.0,
        # Glute drive phase — concentric only
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,   # No impact; smooth loading pattern
    cns_demand="low",          # Steady-state aerobic — minimal CNS cost
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Cycling — Tempo (Zone 3)
# ---------------------------------------------------------------------------
# Threshold cycling. Mechanics identical to easy bike; higher power output
# but no eccentric change — pedal stroke remains concentric-only.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="bike_tempo",
    display_name="Tempo Bike",
    aliases=["tempo bike", "tempo ride", "zone 3 bike", "threshold ride", "sweetspot ride"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.65,
        posterior=0.25,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        "quad_knee": 1.0,   # Concentric pedal push — no eccentric regardless of intensity
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="medium",       # Sustained threshold effort
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Cycling — Intervals (Zone 4/5)
# ---------------------------------------------------------------------------
# High-intensity cycling: VO2max intervals, sprints, or race efforts.
# Still no eccentric component — high power is concentric-only.
# CNS demand is high: maximal neuromuscular recruitment per effort.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="bike_interval",
    display_name="Bike Intervals",
    aliases=["bike intervals", "cycling intervals", "zone 4 bike", "zone 5 bike", "sprint intervals bike"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.65,
        posterior=0.25,
        cns=0.10,
        upper_back=0.0,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        "quad_knee": 1.0,   # No impact — eccentric coefficient unchanged at high intensity
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="high",         # Maximal power output per effort
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Assault Bike / Air Bike
# ---------------------------------------------------------------------------
# Fan bike conditioning combines hard quad/pedal work with upper-body push/pull.
# Scored as time-based because user notes usually provide duration or intervals.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="assault_bike",
    display_name="Assault Bike",
    aliases=["assault bike", "air bike", "echo bike", "fan bike", "bike erg intervals"],
    bucket_distribution=BucketDistribution(
        quad_knee=0.50,
        upper_front=0.20,
        upper_back=0.15,
        posterior=0.05,
        cns=0.10,
    ),
    eccentric_coefficients={
        "quad_knee": 1.0,
        "upper_front": 1.0,
        "upper_back": 1.0,
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="high",
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Swimming — Easy (Zone 1/2)
# ---------------------------------------------------------------------------
# Upper-body pull and push dominant (stroke mechanics); posterior hip
# extension from kick contributes. Near-zero eccentric: water buoyancy
# removes impact loading and provides smooth resistance throughout.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="swim_easy",
    display_name="Easy Swim",
    aliases=["easy swim", "zone 1 swim", "zone 2 swim", "recovery swim", "lap swim easy"],
    bucket_distribution=BucketDistribution(
        upper_back=0.45,
        upper_front=0.25,
        posterior=0.20,
        cns=0.10,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        # Water resistance throughout stroke — no eccentric loading
        "upper_back": 1.0,
        "upper_front": 1.0,
        # Flutter/dolphin kick — buoyancy removes eccentric demand
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,   # No impact; water absorbs all force
    cns_demand="low",
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Swimming — Hard (Zone 4/5)
# ---------------------------------------------------------------------------
# High-intensity swimming: race pace, VO2max sets, or sprint intervals.
# Eccentric coefficients remain at 1.0 — water mechanics don't change
# with intensity. CNS demand rises from maximal neuromuscular recruitment.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="swim_hard",
    display_name="Hard Swim",
    aliases=["hard swim", "swim intervals", "zone 4 swim", "zone 5 swim", "sprint swim"],
    bucket_distribution=BucketDistribution(
        upper_back=0.45,
        upper_front=0.25,
        posterior=0.20,
        cns=0.10,
        quad_knee=0.0,
    ),
    eccentric_coefficients={
        "upper_back": 1.0,   # Water resistance unchanged — no eccentric regardless of speed
        "upper_front": 1.0,
        "posterior": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="high",         # Maximal stroke rate and power — high neuromuscular cost
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="low",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Rowing — Easy (Zone 1/2)
# ---------------------------------------------------------------------------
# Low-intensity rowing ergometer session. Posterior and upper back pull on
# the drive; quad drive off the catch. Stroke is concentric-dominant —
# the return (recovery) is against minimal resistance.
# Distinct from the Hyrox station `rowing_machine` which represents a
# fixed-distance race effort within a Hyrox event.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="row_easy",
    display_name="Easy Row",
    aliases=["easy row", "easy rowing", "zone 1 row", "zone 2 row", "recovery row"],
    bucket_distribution=BucketDistribution(
        posterior=0.40,
        upper_back=0.35,
        quad_knee=0.15,
        cns=0.10,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        # Drive is concentric; recovery is unloaded return
        "posterior": 1.0,
        "upper_back": 1.0,
        "quad_knee": 1.0,
    },
    tendon_coefficient=0.60,   # No impact; smooth cyclical loading
    cns_demand="low",
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Rowing — Hard (Zone 4/5)
# ---------------------------------------------------------------------------
# High-intensity rowing: race pace, 500m repeats, or VO2max efforts.
# Eccentric coefficients unchanged — stroke mechanics are concentric-dominant
# at all intensities. CNS demand rises sharply at high power output.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="row_hard",
    display_name="Hard Row",
    aliases=["hard row", "rowing intervals", "zone 4 row", "zone 5 row", "sprint row"],
    bucket_distribution=BucketDistribution(
        posterior=0.40,
        upper_back=0.35,
        quad_knee=0.15,
        cns=0.10,
        upper_front=0.0,
    ),
    eccentric_coefficients={
        "posterior": 1.0,    # Concentric drive — unchanged at high intensity
        "upper_back": 1.0,
        "quad_knee": 1.0,
    },
    tendon_coefficient=0.60,
    cns_demand="high",         # Maximal power per stroke — significant CNS demand
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="medium",
    hyrox_station=None,
))

# ---------------------------------------------------------------------------
# Hyrox Race Simulation
# ---------------------------------------------------------------------------
# Full Hyrox-format training session: 8× 1 km run + 8 functional stations
# (ski erg, sled push/pull, farmers carry, sandbag lunges, wall balls,
# burpee broad jumps, rowing). All four movement buckets are loaded
# across the session; CNS acts as a cross-bucket accumulating modifier.
# Elevated eccentric coefficients due to impact loading at race intensity —
# running segments and burpee landings drive the eccentric cost.
# ---------------------------------------------------------------------------
register(ExerciseBaseModel(
    exercise_id="hyrox_race_simulation",
    display_name="Hyrox Race Simulation",
    aliases=["hyrox race simulation", "hyrox race", "hyrox simulation", "hyrox training"],
    bucket_distribution=BucketDistribution(
        posterior=0.30,
        quad_knee=0.30,
        upper_back=0.20,
        upper_front=0.10,
        cns=0.10,
    ),
    eccentric_coefficients={
        # Run segments + burpee landings — elevated eccentric per instructions
        "quad_knee": 1.3,
        # Hinge-dominant stations (sled pull, RDL carry positions)
        "posterior": 1.2,
        # Pull stations (ski erg, rowing) — concentric dominant
        "upper_back": 1.0,
        # Push stations (sled push) — concentric dominant
        "upper_front": 1.0,
    },
    tendon_coefficient=0.65,   # Accumulated impact from run segments and burpees
    cns_demand="high",         # Maximal sustained effort across 60–90 min race format
    load_type="time",
    cardiac_primary=True,
    hyrox_relevance="high",
    hyrox_station=None,
))
