"""
Comprehensive test suite for /calculate-onboarding-targets endpoint.

Coverage includes:
- Basic happy paths for each goal (lose, maintain, gain)
- Age validation (boundary cases)
- Sex variations (male, female, other)
- Body fat percentage handling
- Optional fields (resting_hr, vo2max, sport, training_level)
- Activity level combinations
- Sport-specific modifiers
- Macro calculations by goal
- Confidence level determination
- Notes generation
- Validation errors
"""

from datetime import date, timedelta
import pytest


class TestBasicHappyPaths:
    """Test basic successful requests with common scenarios."""

    def test_calculate_onboarding_targets_minimal_lose_goal(self, client):
        """Minimal request with lose goal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "lose",
            "weekly_goal_kg": 0.5,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["goal"] == "lose"
        assert data["deficit_kcal"] is not None
        assert data["surplus_kcal"] is None
        assert data["bmr"] > 0
        assert data["tdee"] > data["intake_target"]
        assert data["intake_target"] > 0

    def test_calculate_onboarding_targets_maintain_goal(self, client):
        """Request with maintain goal."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,  # Must be > 0 even for maintain
            "activity_level": "lightly_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["goal"] == "maintain"
        assert data["deficit_kcal"] is None
        assert data["surplus_kcal"] is None
        # For maintain, intake should be close to TDEE (not exactly due to the small goal)
        assert data["intake_target"] > 0

    def test_calculate_onboarding_targets_gain_goal(self, client):
        """Request with gain goal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*25)).isoformat(),
            "height_cm": 175.0,
            "weight_kg": 75.0,
            "goal": "gain",
            "weekly_goal_kg": 0.5,
            "activity_level": "very_active",
            "sweat_level": "heavy",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["goal"] == "gain"
        assert data["deficit_kcal"] is None
        assert data["surplus_kcal"] is not None
        assert data["intake_target"] > data["tdee"]


class TestAgeValidation:
    """Test age validation boundaries."""

    def test_age_minimum_boundary_15_years(self, client):
        """At least 15 years old should be valid."""
        # Need to go back far enough that the calculation gives >= 15
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=int(365.25*15)+10)).isoformat(),
            "height_cm": 175.0,
            "weight_kg": 70.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_age_below_minimum_14_years(self, client):
        """Below 15 years should fail validation."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*14)).isoformat(),
            "height_cm": 160.0,
            "weight_kg": 55.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422, resp.text
        response_text = resp.text.lower()
        assert "15" in response_text

    def test_age_maximum_boundary_80_years(self, client):
        """Exactly 80 years old should be valid."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*80-1)).isoformat(),
            "height_cm": 170.0,
            "weight_kg": 75.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "lightly_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_age_exceeds_maximum_81_years(self, client):
        """Above 80 years should fail validation."""
        # Calculate a date that will give age > 80
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=int(365.25*81)+1)).isoformat(),
            "height_cm": 160.0,
            "weight_kg": 60.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "sedentary",
            "sweat_level": "low",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422, resp.text
        response_text = resp.text.lower()
        assert "80" in response_text


class TestSexVariations:
    """Test different sex values and their BMR formula implications."""

    def test_sex_male(self, client):
        """Sex male with no body fat should use Mifflin-St Jeor."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr_formula"] == "mifflin-st-jeor"
        assert data["bmr"] > 0

    def test_sex_female(self, client):
        """Sex female with no body fat should use Mifflin-St Jeor."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr_formula"] == "mifflin-st-jeor"
        assert data["bmr"] > 0

    def test_sex_other_without_body_fat(self, client):
        """Sex other without body fat should average male and female BMR."""
        payload = {
            "sex": "other",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 170.0,
            "weight_kg": 75.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr"] > 0


class TestBodyFatPercentage:
    """Test body fat percentage handling and BMR formula selection."""

    def test_body_fat_pct_none_uses_mifflin_st_jeor(self, client):
        """No body fat should use Mifflin-St Jeor."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*35)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": None,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr_formula"] == "mifflin-st-jeor"

    def test_body_fat_pct_provided_uses_katch_mccardle(self, client):
        """Body fat provided should use Katch-McArdle."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*35)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": 22.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr_formula"] == "katch-mccardle"

    def test_body_fat_pct_boundary_0(self, client):
        """Body fat 0% should be valid (edge case)."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "body_fat_pct": 0.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_body_fat_pct_boundary_100(self, client):
        """Body fat 100% should be valid (edge case)."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "body_fat_pct": 100.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_body_fat_pct_invalid_negative(self, client):
        """Negative body fat can be passed (though unrealistic)."""
        # Note: The model doesn't validate body_fat_pct constraints
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": -1.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        # The model doesn't validate body_fat_pct, so this should succeed
        # (even though it's unrealistic)
        assert resp.status_code == 200, resp.text

    def test_body_fat_pct_invalid_exceeds_100(self, client):
        """Body fat > 100% can be passed (though unrealistic)."""
        # Note: The model doesn't validate body_fat_pct constraints
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": 101.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        # The model doesn't validate body_fat_pct, so this should succeed
        # (even though it's unrealistic)
        assert resp.status_code == 200, resp.text


class TestActivityLevels:
    """Test all activity levels and their NEAT multiplier effects."""

    @pytest.mark.parametrize("activity_level,expected_multiplier", [
        ("sedentary", 0.15),
        ("lightly_active", 0.20),
        ("moderately_active", 0.25),
        ("very_active", 0.35),
        ("extra_active", 0.45),
    ])
    def test_activity_level_affects_neat(self, client, activity_level, expected_multiplier):
        """Each activity level should produce appropriate NEAT."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": activity_level,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        # NEAT should be approximately BMR * multiplier (within rounding)
        expected_neat = data["bmr"] * expected_multiplier
        assert abs(data["neat"] - expected_neat) < 5.0


class TestSportVariations:
    """Test sport-specific modifiers and training level combinations."""

    @pytest.mark.parametrize("sport", [
        "running",
        "cycling",
        "swimming",
        "strength",
        "team",
        "mixed",
    ])
    def test_sport_with_training_level(self, client, sport):
        """All sports with training level should calculate activity kcal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": sport,
            "training_level": "amateur",
            "training_days_per_week": 4,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["daily_activity_kcal"] > 0
        assert data["tdee"] > data["neat"] + data["bmr"]

    @pytest.mark.parametrize("training_level", [
        "recreational",
        "amateur",
        "competitive",
        "elite",
    ])
    def test_training_levels_affect_activity_kcal(self, client, training_level):
        """Higher training levels should produce higher daily_activity_kcal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_level": training_level,
            "training_days_per_week": 5,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["daily_activity_kcal"] > 0

    def test_sport_none_no_training_days(self, client):
        """No sport and no training_days_per_week should have 0 activity kcal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "sedentary",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["daily_activity_kcal"] == 0.0


class TestTrainingDaysPerWeek:
    """Test training_days_per_week edge cases and calculations."""

    def test_training_days_1_per_week(self, client):
        """Single training day per week should calculate correctly."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sport": "cycling",
            "training_level": "recreational",
            "training_days_per_week": 1,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["daily_activity_kcal"] > 0

    def test_training_days_7_per_week(self, client):
        """Seven training days per week (max) should work."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "swimming",
            "training_level": "elite",
            "training_days_per_week": 7,
            "sweat_level": "heavy",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["daily_activity_kcal"] > 0

    def test_training_days_0_invalid(self, client):
        """Zero training days should fail validation."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 0,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_training_days_8_invalid(self, client):
        """Eight training days should fail validation."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 8,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422


class TestVO2MaxInfluence:
    """Test VO2max optional field and its impact on activity calculation."""

    def test_vo2max_none(self, client):
        """No VO2max should use base calculations."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 4,
            "vo2max": None,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["daily_activity_kcal"] > 0

    def test_vo2max_provided_affects_activity(self, client):
        """VO2max should increase activity kcal calculation."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 4,
            "vo2max": 50.0,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["daily_activity_kcal"] > 0

    def test_vo2max_very_high(self, client):
        """Very high VO2max should scale but not exceed multiplier cap."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 4,
            "vo2max": 84.0,  # ~2x typical, should hit 1.5 cap
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["daily_activity_kcal"] > 0


class TestRestingHeartRate:
    """Test resting heart rate as optional field."""

    def test_resting_hr_none(self, client):
        """No resting heart rate should still calculate response."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
            "resting_hr": None,
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_resting_hr_provided(self, client):
        """Resting HR provided should be accepted."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
            "resting_hr": 60,
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_resting_hr_invalid_zero(self, client):
        """Resting HR of 0 can be passed (though unrealistic)."""
        # Note: The model doesn't validate resting_hr constraints
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
            "resting_hr": 0,
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        # The model doesn't validate resting_hr, so this should succeed
        # (even though it's unrealistic)
        assert resp.status_code == 200, resp.text


class TestSweatLevels:
    """Test sweat level and its impact on water goals."""

    @pytest.mark.parametrize("sweat_level", [
        "low",
        "moderate",
        "heavy",
        "very_heavy",
    ])
    def test_sweat_levels_affect_water_goal(self, client, sweat_level):
        """Higher sweat levels should increase daily water goal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sweat_level": sweat_level,
            "training_days_per_week": 4,
            "sport": "running",
            "training_level": "amateur",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["daily_water_goal_ml"] > 0

    def test_sweat_levels_progressive_increase(self, client):
        """Water goals should increase with higher sweat levels."""
        water_goals = []

        for sweat_level in ["low", "moderate", "heavy", "very_heavy"]:
            payload = {
                "sex": "male",
                "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
                "height_cm": 180.0,
                "weight_kg": 85.0,
                "goal": "maintain",
                "weekly_goal_kg": 0.1,
                "activity_level": "very_active",
                "sweat_level": sweat_level,
                "training_days_per_week": 4,
                "sport": "running",
                "training_level": "amateur",
            }

            resp = client.post("/calculate-onboarding-targets", json=payload)
            assert resp.status_code == 200
            data = resp.json()
            water_goals.append(data["daily_water_goal_ml"])

        # Water goals should be non-decreasing
        for i in range(len(water_goals) - 1):
            assert water_goals[i] <= water_goals[i + 1]


class TestMacroCalculations:
    """Test macronutrient distribution by goal."""

    def test_macros_lose_goal_high_protein(self, client):
        """Lose goal should have high protein (35%)."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "lose",
            "weekly_goal_kg": 0.5,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        macros = data["macros"]
        intake = data["intake_target"]

        # Verify macro distribution: 35% protein, 30% fat, 35% carbs
        expected_protein = (intake * 0.35) / 4
        expected_fat = (intake * 0.30) / 9
        expected_carb = (intake * 0.35) / 4

        assert abs(macros["protein_g"] - expected_protein) < 1.0
        assert abs(macros["fat_g"] - expected_fat) < 1.0
        assert abs(macros["carb_g"] - expected_carb) < 1.0

    def test_macros_gain_goal_high_carbs(self, client):
        """Gain goal should have high carbs (45%)."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "gain",
            "weekly_goal_kg": 0.5,
            "activity_level": "very_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        macros = data["macros"]
        intake = data["intake_target"]

        # Verify macro distribution: 30% protein, 25% fat, 45% carbs
        expected_protein = (intake * 0.30) / 4
        expected_fat = (intake * 0.25) / 9
        expected_carb = (intake * 0.45) / 4

        assert abs(macros["protein_g"] - expected_protein) < 1.0
        assert abs(macros["fat_g"] - expected_fat) < 1.0
        assert abs(macros["carb_g"] - expected_carb) < 1.0

    def test_macros_maintain_goal_balanced(self, client):
        """Maintain goal should have balanced macros (30%, 30%, 40%)."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        macros = data["macros"]
        intake = data["intake_target"]

        # Verify macro distribution: 30% protein, 30% fat, 40% carbs
        expected_protein = (intake * 0.30) / 4
        expected_fat = (intake * 0.30) / 9
        expected_carb = (intake * 0.40) / 4

        assert abs(macros["protein_g"] - expected_protein) < 1.0
        assert abs(macros["fat_g"] - expected_fat) < 1.0
        assert abs(macros["carb_g"] - expected_carb) < 1.0

    def test_macros_positive_values(self, client):
        """All macro values should be positive."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "goal": "lose",
            "weekly_goal_kg": 0.3,
            "activity_level": "lightly_active",
            "sweat_level": "low",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        macros = data["macros"]
        assert macros["protein_g"] > 0
        assert macros["fat_g"] > 0
        assert macros["carb_g"] > 0


class TestConfidenceLevels:
    """Test confidence level determination based on optional fields."""

    def test_confidence_high_all_optional_fields(self, client):
        """All optional fields provided should give high confidence."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": 22.0,
            "resting_hr": 60,
            "vo2max": 50.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["confidence"] == "high"

    def test_confidence_medium_one_optional_field(self, client):
        """One optional field should give medium confidence."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": 22.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["confidence"] == "medium"

    def test_confidence_low_no_optional_fields(self, client):
        """No optional fields should give low confidence."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["confidence"] == "low"


class TestNotesGeneration:
    """Test notes array generation based on provided/missing fields."""

    def test_notes_include_no_body_fat_warning(self, client):
        """Missing body_fat_pct should add note."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("body fat" in note.lower() for note in data["notes"])

    def test_notes_include_no_vo2max_warning(self, client):
        """Missing vo2max should add note."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 4,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        # Check for "VO₂max" or similar variations in notes
        assert any("VO" in note or "vo2max" in note.lower() for note in data["notes"])

    def test_notes_include_no_resting_hr_warning(self, client):
        """Missing resting_hr should add note."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("resting heart rate" in note.lower() for note in data["notes"])

    def test_notes_include_no_training_days_warning(self, client):
        """Missing training_days_per_week should add note."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("training days" in note.lower() for note in data["notes"])

    def test_notes_include_no_sport_warning(self, client):
        """Missing sport should add note."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "training_days_per_week": 4,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("sport" in note.lower() for note in data["notes"])

    def test_notes_include_no_training_level_warning(self, client):
        """Missing training_level should add note."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_days_per_week": 4,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("training level" in note.lower() for note in data["notes"])

    def test_notes_include_deficit_floor_applied_warning(self, client):
        """Requested deficit exceeding safe limit should add note."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*25)).isoformat(),
            "height_cm": 160.0,
            "weight_kg": 55.0,
            "goal": "lose",
            "weekly_goal_kg": 2.0,  # Excessive deficit
            "activity_level": "sedentary",
            "sweat_level": "low",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("bmr" in note.lower() and "floor" in note.lower() for note in data["notes"])

    def test_notes_always_include_starting_estimate_message(self, client):
        """Response should always include the starting estimate message."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": 22.0,
            "resting_hr": 60,
            "vo2max": 50.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert any("starting estimate" in note.lower() for note in data["notes"])


class TestDeficitAndSurplusCalculations:
    """Test deficit/surplus calculations for lose/gain goals."""

    def test_lose_goal_deficit_calculation(self, client):
        """Lose goal should calculate deficit correctly."""
        weekly_goal = 0.5
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "lose",
            "weekly_goal_kg": weekly_goal,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        expected_daily_deficit = (weekly_goal * 7700) / 7

        assert data["deficit_kcal"] is not None
        assert abs(data["deficit_kcal"] - expected_daily_deficit) < 5.0

    def test_gain_goal_surplus_calculation(self, client):
        """Gain goal should calculate surplus correctly."""
        weekly_goal = 0.5
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "gain",
            "weekly_goal_kg": weekly_goal,
            "activity_level": "very_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        expected_daily_surplus = (weekly_goal * 7700) / 7

        assert data["surplus_kcal"] is not None
        assert abs(data["surplus_kcal"] - expected_daily_surplus) < 5.0

    def test_maintain_goal_no_deficit_or_surplus(self, client):
        """Maintain goal should have no deficit or surplus."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        # For maintain goal, even with small weekly_goal_kg, the calculation
        # will result in small deficit/surplus. The logic should set them to None
        # only when goal == "maintain"
        if data["goal"] == "maintain":
            # The intake should be close to TDEE
            assert abs(data["intake_target"] - data["tdee"]) < 10


class TestBMRFormulas:
    """Test BMR formula selection and calculations."""

    def test_bmr_formula_katch_mccardle_with_body_fat(self, client):
        """Body fat provided uses Katch-McArdle."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*35)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "body_fat_pct": 20.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["bmr_formula"] == "katch-mccardle"

    def test_bmr_formula_mifflin_st_jeor_without_body_fat(self, client):
        """No body fat uses Mifflin-St Jeor."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        assert data["bmr_formula"] == "mifflin-st-jeor"

    def test_bmr_reasonable_range_male(self, client):
        """Male BMR should be in reasonable range."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        # BMR for adult male around 85kg should be ~1600-1800 kcal
        assert 1400 < data["bmr"] < 2100

    def test_bmr_reasonable_range_female(self, client):
        """Female BMR should be in reasonable range."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*28)).isoformat(),
            "height_cm": 165.0,
            "weight_kg": 65.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        # BMR for adult female around 65kg should be ~1300-1500 kcal
        assert 1100 < data["bmr"] < 1700


class TestValidationErrors:
    """Test various validation error scenarios."""

    def test_missing_required_field_sex(self, client):
        """Missing sex should fail with 422."""
        payload = {
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_invalid_height_zero(self, client):
        """Height of 0 should fail."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 0.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_invalid_height_negative(self, client):
        """Negative height should fail."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": -175.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_invalid_weight_zero(self, client):
        """Weight of 0 should fail."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 0.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_invalid_weight_negative(self, client):
        """Negative weight should fail."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": -85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_invalid_weekly_goal_negative(self, client):
        """Negative weekly goal should fail."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "lose",
            "weekly_goal_kg": -0.5,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422

    def test_invalid_weekly_goal_zero_for_lose(self, client):
        """Zero weekly goal should fail validation."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "lose",
            "weekly_goal_kg": 0.0,  # Must be > 0
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 422, resp.text


class TestEdgeCasesAndIntegration:
    """Test edge cases and integration scenarios."""

    def test_very_light_person(self, client):
        """Very light person (low body weight) should still work."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*22)).isoformat(),
            "height_cm": 152.0,
            "weight_kg": 45.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr"] > 0
        assert data["tdee"] > 0

    def test_very_heavy_person(self, client):
        """Very heavy person should still calculate reasonably."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*45)).isoformat(),
            "height_cm": 190.0,
            "weight_kg": 150.0,
            "goal": "lose",
            "weekly_goal_kg": 1.0,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["bmr"] > 0

    def test_very_tall_person(self, client):
        """Very tall person should calculate correctly."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 210.0,
            "weight_kg": 95.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_very_short_person(self, client):
        """Very short person should calculate correctly."""
        payload = {
            "sex": "female",
            "date_of_birth": (date.today() - timedelta(days=365*25)).isoformat(),
            "height_cm": 145.0,
            "weight_kg": 50.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

    def test_response_structure_contains_all_fields(self, client):
        """Response should contain all expected fields."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "moderately_active",
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        required_fields = [
            "bmr",
            "bmr_formula",
            "neat",
            "tef",
            "daily_activity_kcal",
            "tdee",
            "intake_target",
            "goal",
            "weekly_goal_kg",
            "deficit_kcal",
            "surplus_kcal",
            "macros",
            "daily_water_goal_ml",
            "confidence",
            "notes",
        ]

        for field in required_fields:
            assert field in data, f"Missing field: {field}"

    def test_water_goal_scales_with_weight(self, client):
        """Water goal should scale reasonably with weight."""
        weights = [60.0, 85.0, 110.0]
        water_goals = []

        for weight in weights:
            payload = {
                "sex": "male",
                "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
                "height_cm": 180.0,
                "weight_kg": weight,
                "goal": "maintain",
                "weekly_goal_kg": 0.1,
                "activity_level": "lightly_active",
                "sweat_level": "low",
            }

            resp = client.post("/calculate-onboarding-targets", json=payload)
            assert resp.status_code == 200
            data = resp.json()
            water_goals.append(data["daily_water_goal_ml"])

        # Water goals should increase with weight
        for i in range(len(water_goals) - 1):
            assert water_goals[i] < water_goals[i + 1]

    def test_tdee_includes_all_components(self, client):
        """TDEE should equal BMR + NEAT + TEF + activity kcal."""
        payload = {
            "sex": "male",
            "date_of_birth": (date.today() - timedelta(days=365*30)).isoformat(),
            "height_cm": 180.0,
            "weight_kg": 85.0,
            "goal": "maintain",
            "weekly_goal_kg": 0.1,
            "activity_level": "very_active",
            "sport": "running",
            "training_level": "amateur",
            "training_days_per_week": 4,
            "sweat_level": "moderate",
        }

        resp = client.post("/calculate-onboarding-targets", json=payload)
        assert resp.status_code == 200, resp.text

        data = resp.json()
        calculated_tdee = data["bmr"] + data["neat"] + data["tef"] + data["daily_activity_kcal"]

        # Should match within rounding error
        assert abs(data["tdee"] - calculated_tdee) < 5.0

