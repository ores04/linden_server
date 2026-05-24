from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from calorie_estimation_utils import compute_bmr

router = APIRouter(tags=["calorie-estimation"])

K_ACTIVE = 0.15
K_REST = 0.05

_SPORT_MET: dict[str, float] = {
    "running": 9.8,
    "cycling": 7.5,
    "swimming": 8.3,
    "team": 7.0,
    "mixed": 8.0,
    "strength": 5.0,
}

_BASE_NEAT: dict[str, float] = {
    "recreational": 300.0,
    "amateur": 450.0,
    "competitive": 600.0,
    "elite": 800.0,
}

_SPORT_NEAT_MOD: dict[str, float] = {
    "running": 1.10,
    "cycling": 1.05,
    "swimming": 1.10,
    "strength": 0.95,
    "team": 1.05,
    "mixed": 1.10,
}


class ProfileInput(BaseModel):
    sex: Literal["male", "female"]
    age: int = Field(gt=0)
    height_cm: float = Field(gt=0)
    weight_kg: float = Field(gt=0)
    body_fat_pct: float | None = Field(default=None, ge=0, le=100)


class DayInput(BaseModel):
    calories_in: float
    water_ml: float
    weight_kg: float


class ExerciseInput(BaseModel):
    sets: int = Field(gt=0)
    reps: int = Field(gt=0)
    weight_kg: float = Field(ge=0)
    rep_duration_s: float = Field(default=3.0, gt=0)


class SessionInput(BaseModel):
    total_duration_min: float = Field(gt=0)
    exercises: list[ExerciseInput]


class ProcessCaloriesRequest(BaseModel):
    profile: ProfileInput
    day: DayInput
    previous_day: DayInput | None = None
    session: SessionInput | None = None


class SessionEstimate(BaseModel):
    kcal_active: float
    kcal_rest: float
    epoc_kcal: float
    kcal_total: float
    session_load_kg: float
    time_under_tension_s: float
    intensity_score: float


class ProcessCaloriesResponse(BaseModel):
    bmr: float
    bmr_formula: Literal["katch-mccArdle", "mifflin-st-jeor"]
    tef: float
    neat: float
    non_activity_expenditure: float
    residual: float
    estimated_activity_kcal: float
    implied_balance: float | None
    session: SessionEstimate | None


class ColdProfileInput(BaseModel):
    sex: Literal["male", "female"]
    age: int = Field(gt=0)
    height_cm: float = Field(gt=0)
    weight_kg: float = Field(gt=0)
    body_fat_pct: float | None = Field(default=None, ge=0, le=100)
    sport: Literal["running", "cycling", "swimming", "strength", "team", "mixed"]
    training_level: Literal["recreational", "amateur", "competitive", "elite"]
    resting_hr: int | None = Field(default=None, gt=0)
    vo2max: float | None = Field(default=None, gt=0)


class CardioInput(BaseModel):
    avg_hr: int | None = Field(default=None, gt=0)
    distance_km: float | None = Field(default=None, gt=0)


class ColdSessionInput(BaseModel):
    type: Literal["strength", "cardio"]
    total_duration_min: float = Field(gt=0)
    exercises: list[ExerciseInput] | None = None
    cardio: CardioInput | None = None


class EstimateCaloriesColdRequest(BaseModel):
    profile: ColdProfileInput
    session: ColdSessionInput | None = None


class ColdSessionEstimate(BaseModel):
    type: Literal["strength", "cardio"]
    kcal_total: float
    epoc_kcal: float | None
    intensity_score: float | None
    method_used: Literal["karvonen", "hr-formula", "met-fallback"]


class EstimateCaloriesColdResponse(BaseModel):
    bmr: float
    bmr_formula: Literal["katch-mccardle", "mifflin-st-jeor"]
    neat: float
    tef: float
    non_activity_expenditure: float
    tdee_estimate: float
    estimated_activity_kcal: float | None
    confidence: Literal["high", "medium", "low"]
    session: ColdSessionEstimate | None
    notes: list[str]


def _r2(value: float) -> float:
    return round(value, 2)


@router.post("/process-calories", response_model=ProcessCaloriesResponse)
async def process_calories(req: ProcessCaloriesRequest) -> ProcessCaloriesResponse:
    profile = req.profile
    day = req.day
    bmr_formula: Literal["katch-mccArdle", "mifflin-st-jeor"]

    bmr, shared_formula = compute_bmr(
        sex=profile.sex,
        age=profile.age,
        height_cm=profile.height_cm,
        weight_kg=profile.weight_kg,
        body_fat_pct=profile.body_fat_pct,
    )
    bmr_formula = "katch-mccArdle" if shared_formula == "katch-mccardle" else "mifflin-st-jeor"

    tef = day.calories_in * 0.10
    neat = bmr * 0.22
    non_activity_expenditure = bmr + neat + tef
    residual = day.calories_in - non_activity_expenditure

    implied_balance: float | None = None
    if req.previous_day is not None:
        raw_delta_kg = day.weight_kg - req.previous_day.weight_kg
        water_delta_kg = ((day.water_ml - req.previous_day.water_ml) / 1000) * 0.9
        adjusted_delta_kg = raw_delta_kg - water_delta_kg
        implied_balance = adjusted_delta_kg * 7700

    session_out: SessionEstimate | None = None
    estimated_activity_kcal = residual

    if req.session is not None:
        time_under_tension = 0.0
        session_load = 0.0
        for exercise in req.session.exercises:
            time_under_tension += exercise.sets * exercise.reps * exercise.rep_duration_s
            session_load += exercise.sets * exercise.reps * exercise.weight_kg

        rest_time_s = max(0.0, (req.session.total_duration_min * 60) - time_under_tension)

        kcal_active = time_under_tension * K_ACTIVE
        kcal_rest = rest_time_s * K_REST
        kcal_session = kcal_active + kcal_rest

        intensity_score = session_load / (profile.weight_kg * req.session.total_duration_min)
        if intensity_score > 1.5:
            epoc_kcal = 200.0
        elif intensity_score > 0.8:
            epoc_kcal = 100.0
        else:
            epoc_kcal = 50.0

        activity_expenditure = kcal_session + epoc_kcal
        estimated_activity_kcal = activity_expenditure

        session_out = SessionEstimate(
            kcal_active=_r2(kcal_active),
            kcal_rest=_r2(kcal_rest),
            epoc_kcal=_r2(epoc_kcal),
            kcal_total=_r2(activity_expenditure),
            session_load_kg=_r2(session_load),
            time_under_tension_s=_r2(time_under_tension),
            intensity_score=_r2(intensity_score),
        )

    return ProcessCaloriesResponse(
        bmr=_r2(bmr),
        bmr_formula=bmr_formula,
        tef=_r2(tef),
        neat=_r2(neat),
        non_activity_expenditure=_r2(non_activity_expenditure),
        residual=_r2(residual),
        estimated_activity_kcal=_r2(estimated_activity_kcal),
        implied_balance=_r2(implied_balance) if implied_balance is not None else None,
        session=session_out,
    )


# ── /calculate-onboarding-targets ────────────────────────────────────────────

_ACTIVITY_MULTIPLIERS: dict[str, float] = {
    "sedentary": 0.15,
    "lightly_active": 0.20,
    "moderately_active": 0.25,
    "very_active": 0.35,
    "extra_active": 0.45,
}

_ONBOARDING_SPORT_MODIFIERS: dict[str, float] = {
    "running": 1.10,
    "cycling": 1.05,
    "swimming": 1.10,
    "strength": 0.95,
    "team": 1.05,
    "mixed": 1.10,
}

_BASE_KCAL_PER_HOUR: dict[str, dict[str, int]] = {
    "running":  {"recreational": 500, "amateur": 600, "competitive": 700, "elite": 800},
    "cycling":  {"recreational": 450, "amateur": 550, "competitive": 650, "elite": 750},
    "swimming": {"recreational": 500, "amateur": 600, "competitive": 700, "elite": 800},
    "strength": {"recreational": 300, "amateur": 380, "competitive": 450, "elite": 520},
    "team":     {"recreational": 450, "amateur": 530, "competitive": 620, "elite": 700},
    "mixed":    {"recreational": 420, "amateur": 520, "competitive": 620, "elite": 720},
}

_SWEAT_MODIFIERS: dict[str, float] = {
    "low": 0.75,
    "moderate": 1.00,
    "heavy": 1.50,
    "very_heavy": 2.00,
}


class OnboardingTargetsRequest(BaseModel):
    sex: Literal["male", "female", "other"]
    date_of_birth: date
    height_cm: float = Field(gt=0)
    weight_kg: float = Field(gt=0)
    body_fat_pct: float | None = None
    goal: Literal["lose", "maintain", "gain"]
    weekly_goal_kg: float = Field(gt=0)
    activity_level: Literal["sedentary", "lightly_active", "moderately_active", "very_active", "extra_active"]
    sport: Literal["running", "cycling", "swimming", "strength", "team", "mixed"] | None = None
    training_level: Literal["recreational", "amateur", "competitive", "elite"] | None = None
    training_days_per_week: int | None = Field(default=None, ge=1, le=7)
    sweat_level: Literal["low", "moderate", "heavy", "very_heavy"]
    resting_hr: int | None = None
    vo2max: float | None = None

    @model_validator(mode="after")
    def _validate_age(self) -> "OnboardingTargetsRequest":
        age = int((date.today() - self.date_of_birth).days / 365.25)
        if age < 15:
            raise ValueError("Age derived from date_of_birth must be at least 15.")
        if age > 80:
            raise ValueError("Age derived from date_of_birth must be at most 80.")
        return self


class _MacroTargets(BaseModel):
    protein_g: float
    fat_g: float
    carb_g: float


class OnboardingTargetsResponse(BaseModel):
    bmr: float
    bmr_formula: Literal["katch-mccardle", "mifflin-st-jeor"]
    neat: float
    tef: float
    daily_activity_kcal: float
    tdee: float
    intake_target: float
    goal: Literal["lose", "maintain", "gain"]
    weekly_goal_kg: float
    deficit_kcal: float | None
    surplus_kcal: float | None
    macros: _MacroTargets
    daily_water_goal_ml: int
    confidence: Literal["high", "medium", "low"]
    notes: list[str]


@router.post("/calculate-onboarding-targets", response_model=OnboardingTargetsResponse)
async def calculate_onboarding_targets(req: OnboardingTargetsRequest) -> OnboardingTargetsResponse:
    age = int((date.today() - req.date_of_birth).days / 365.25)

    # BMR — handle "other" by averaging male + female Mifflin-St Jeor
    if req.sex == "other" and req.body_fat_pct is None:
        bmr_male, _ = compute_bmr(sex="male", age=age, height_cm=req.height_cm,
                                   weight_kg=req.weight_kg, body_fat_pct=None)
        bmr_female, bmr_formula = compute_bmr(sex="female", age=age, height_cm=req.height_cm,
                                               weight_kg=req.weight_kg, body_fat_pct=None)
        bmr = (bmr_male + bmr_female) / 2
    else:
        # Katch-McArdle is sex-neutral; for "other" with body_fat_pct either sex gives same result
        effective_sex: Literal["male", "female"] = "male" if req.sex != "female" else "female"
        bmr, bmr_formula = compute_bmr(sex=effective_sex, age=age, height_cm=req.height_cm,
                                        weight_kg=req.weight_kg, body_fat_pct=req.body_fat_pct)

    # NEAT
    neat = (bmr * _ACTIVITY_MULTIPLIERS[req.activity_level]) * _ONBOARDING_SPORT_MODIFIERS.get(req.sport or "", 1.0)

    # TEF
    tef = bmr * 0.10

    # Daily activity kcal
    if req.training_days_per_week is not None:
        effective_sport = req.sport or "mixed"
        effective_level = req.training_level or "recreational"
        base = _BASE_KCAL_PER_HOUR[effective_sport][effective_level]
        if req.vo2max is not None:
            vo2_scalar = min(req.vo2max / 42.0, 1.5)
            session_kcal = base * 1.0 * vo2_scalar
        else:
            session_kcal = float(base)
        daily_activity_kcal = (session_kcal * req.training_days_per_week) / 7
    else:
        daily_activity_kcal = 0.0

    # TDEE
    tdee = bmr + neat + tef + daily_activity_kcal

    # Intake target
    daily_delta = (req.weekly_goal_kg * 7700) / 7
    bmr_floor_applied = False
    deficit_kcal: float | None = None
    surplus_kcal: float | None = None

    if req.goal == "lose":
        intake_target = max(tdee - daily_delta, bmr)
        bmr_floor_applied = intake_target == bmr
        deficit_kcal = float(round(tdee - intake_target))
    elif req.goal == "gain":
        intake_target = tdee + daily_delta
        surplus_kcal = float(round(intake_target - tdee))
    else:
        intake_target = tdee

    # Macros — protein anchored to body weight (1.5–2 g/kg), fat & carbs % of intake
    if req.goal == "lose":
        protein_g = req.weight_kg * 2.0
        fat_pct, carb_pct = 0.35, 0.30
    elif req.goal == "gain":
        protein_g = req.weight_kg * 1.75
        fat_pct, carb_pct = 0.30, 0.40
    else:
        protein_g = req.weight_kg * 1.6
        fat_pct, carb_pct = 0.35, 0.35

    fat_g = (intake_target * fat_pct) / 9
    carb_g = (intake_target * carb_pct) / 4

    # Water target
    base_water_ml = req.weight_kg * 35
    activity_water_ml = ((req.training_days_per_week or 0) * 500) / 7
    daily_water_ml = round(base_water_ml + (activity_water_ml * _SWEAT_MODIFIERS[req.sweat_level]))

    # Confidence
    optional_count = sum([
        req.body_fat_pct is not None,
        req.resting_hr is not None,
        req.vo2max is not None,
    ])
    if optional_count == 3:
        confidence: Literal["high", "medium", "low"] = "high"
    elif optional_count >= 1:
        confidence = "medium"
    else:
        confidence = "low"

    # Notes
    notes: list[str] = []
    if req.body_fat_pct is None:
        notes.append("No body fat % provided — BMR may be less accurate for athletes.")
    if req.vo2max is None:
        notes.append("No VO₂max provided — activity expenditure uses population averages.")
    if req.resting_hr is None:
        notes.append("No resting heart rate — Karvonen HR correction unavailable until set.")
    if req.training_days_per_week is None:
        notes.append("Training days not set — activity expenditure excluded from TDEE.")
    if req.sport is None:
        notes.append("No sport set — mixed sport averages used for activity estimate.")
    if req.training_level is None:
        notes.append("No training level set — recreational defaults applied.")
    if bmr_floor_applied:
        notes.append("Requested deficit exceeds safe limit — intake target set to BMR floor.")
    notes.append("These targets are a starting estimate. They will improve after 14 days of logging.")

    return OnboardingTargetsResponse(
        bmr=_r2(bmr),
        bmr_formula=bmr_formula,
        neat=_r2(neat),
        tef=_r2(tef),
        daily_activity_kcal=_r2(daily_activity_kcal),
        tdee=_r2(tdee),
        intake_target=_r2(intake_target),
        goal=req.goal,
        weekly_goal_kg=req.weekly_goal_kg,
        deficit_kcal=deficit_kcal,
        surplus_kcal=surplus_kcal,
        macros=_MacroTargets(
            protein_g=_r2(protein_g),
            fat_g=_r2(fat_g),
            carb_g=_r2(carb_g),
        ),
        daily_water_goal_ml=daily_water_ml,
        confidence=confidence,
        notes=notes,
    )
