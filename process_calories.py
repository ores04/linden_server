from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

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


@router.post("/estimate-calories-cold", response_model=EstimateCaloriesColdResponse)
async def estimate_calories_cold(req: EstimateCaloriesColdRequest) -> EstimateCaloriesColdResponse:
    profile = req.profile
    notes: list[str] = []

    bmr, bmr_formula = compute_bmr(
        sex=profile.sex,
        age=profile.age,
        height_cm=profile.height_cm,
        weight_kg=profile.weight_kg,
        body_fat_pct=profile.body_fat_pct,
    )

    base_neat = _BASE_NEAT[profile.training_level]
    neat = base_neat * _SPORT_NEAT_MOD[profile.sport]
    tef = bmr * 0.10
    non_activity_expenditure = bmr + neat + tef

    estimated_activity_kcal: float | None = None
    session_out: ColdSessionEstimate | None = None
    method_used: Literal["karvonen", "hr-formula", "met-fallback"] | None = None

    if req.session is not None:
        session = req.session
        if session.type == "strength":
            if not session.exercises:
                raise HTTPException(
                    status_code=422,
                    detail="session.exercises is required when session.type is 'strength'",
                )

            time_under_tension = 0.0
            session_load = 0.0
            for exercise in session.exercises:
                time_under_tension += exercise.sets * exercise.reps * exercise.rep_duration_s
                session_load += exercise.sets * exercise.reps * exercise.weight_kg

            rest_time_s = max(0.0, (session.total_duration_min * 60) - time_under_tension)
            kcal_session = (time_under_tension * K_ACTIVE) + (rest_time_s * K_REST)
            intensity_score = session_load / (profile.weight_kg * session.total_duration_min)
            if intensity_score > 1.5:
                epoc_kcal = 200.0
            elif intensity_score > 0.8:
                epoc_kcal = 100.0
            else:
                epoc_kcal = 50.0

            estimated_activity_kcal = kcal_session + epoc_kcal
            method_used = "met-fallback"
            session_out = ColdSessionEstimate(
                type="strength",
                kcal_total=_r2(estimated_activity_kcal),
                epoc_kcal=_r2(epoc_kcal),
                intensity_score=_r2(intensity_score),
                method_used=method_used,
            )
        else:
            if session.cardio is None:
                raise HTTPException(
                    status_code=422,
                    detail="session.cardio is required when session.type is 'cardio'",
                )

            avg_hr = session.cardio.avg_hr
            distance_km = session.cardio.distance_km

            if avg_hr is not None and profile.resting_hr is not None:
                hr_max_est = 220 - profile.age
                max_reserve = hr_max_est - profile.resting_hr
                if max_reserve <= 0:
                    raise HTTPException(
                        status_code=422,
                        detail="Invalid heart-rate inputs: resting_hr must be below estimated HR max",
                    )
                hr_reserve = avg_hr - profile.resting_hr
                intensity_pct = max(0.0, min(1.0, hr_reserve / max_reserve))

                if profile.vo2max is not None:
                    vo2_session = profile.vo2max * intensity_pct
                else:
                    vo2max_est = 15 * (hr_max_est / profile.resting_hr)
                    vo2_session = vo2max_est * intensity_pct

                estimated_activity_kcal = (
                    vo2_session * (profile.weight_kg / 1000.0) * session.total_duration_min * 5
                )
                method_used = "karvonen"
            elif avg_hr is not None:
                if profile.sex == "male":
                    estimated_activity_kcal = (
                        (
                            (profile.age * 0.2017)
                            + (profile.weight_kg * 0.09036)
                            + (avg_hr * 0.6309)
                            - 55.0969
                        )
                        * session.total_duration_min
                        / 4.184
                    )
                else:
                    estimated_activity_kcal = (
                        (
                            (profile.age * 0.1695)
                            + (profile.weight_kg * 0.074)
                            + (avg_hr * 0.4472)
                            - 20.4022
                        )
                        * session.total_duration_min
                        / 4.184
                    )
                method_used = "hr-formula"
            elif distance_km is not None:
                met = _SPORT_MET[profile.sport]
                estimated_activity_kcal = met * profile.weight_kg * (session.total_duration_min / 60.0)
                method_used = "met-fallback"
                notes.append("No HR data provided - MET fallback used, expect around +/-25% error.")
            else:
                estimated_activity_kcal = None
                notes.append("Cardio session is missing HR and distance data - add avg_hr or distance_km for activity estimation.")

            if estimated_activity_kcal is not None and method_used is not None:
                session_out = ColdSessionEstimate(
                    type="cardio",
                    kcal_total=_r2(estimated_activity_kcal),
                    epoc_kcal=None,
                    intensity_score=None,
                    method_used=method_used,
                )
    else:
        notes.append("No session data provided - add workout duration and intensity data to estimate activity calories.")

    provided_count = sum(
        [
            1 if profile.body_fat_pct is not None else 0,
            1 if profile.resting_hr is not None else 0,
            1 if profile.vo2max is not None else 0,
        ]
    )
    if req.session is None or method_used == "met-fallback":
        confidence: Literal["high", "medium", "low"] = "low"
    elif provided_count == 3:
        confidence = "high"
    elif provided_count >= 2:
        confidence = "medium"
    else:
        confidence = "low"

    if profile.body_fat_pct is None:
        notes.append("No body fat percentage provided - BMR may be less accurate for trained athletes.")
    if profile.resting_hr is None:
        notes.append("Add resting_hr to improve cardio intensity personalization.")
    if profile.vo2max is None:
        notes.append("Add vo2max to improve oxygen-use and energy-cost estimates.")
    if not notes:
        notes.append("Tracking multiple days of sessions and body weight would improve personalization further.")

    tdee_estimate = non_activity_expenditure + (estimated_activity_kcal or 0.0)

    return EstimateCaloriesColdResponse(
        bmr=_r2(bmr),
        bmr_formula=bmr_formula,
        neat=_r2(neat),
        tef=_r2(tef),
        non_activity_expenditure=_r2(non_activity_expenditure),
        tdee_estimate=_r2(tdee_estimate),
        estimated_activity_kcal=_r2(estimated_activity_kcal) if estimated_activity_kcal is not None else None,
        confidence=confidence,
        session=session_out,
        notes=notes,
    )


