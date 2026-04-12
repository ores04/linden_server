from typing import Literal

BmrFormula = Literal["katch-mccardle", "mifflin-st-jeor"]


def compute_bmr(
    *,
    sex: Literal["male", "female"],
    age: int,
    height_cm: float,
    weight_kg: float,
    body_fat_pct: float | None,
) -> tuple[float, BmrFormula]:
    """Compute BMR via Katch-McArdle when body fat is known, otherwise Mifflin-St Jeor."""
    if body_fat_pct is not None:
        lean_mass = weight_kg * (1 - body_fat_pct / 100)
        return 370 + (21.6 * lean_mass), "katch-mccardle"

    sex_offset = 5 if sex == "male" else -161
    bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + sex_offset
    return bmr, "mifflin-st-jeor"

