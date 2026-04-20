# Comprehensive Test Suite for `/calculate-onboarding-targets`

## Overview
This test suite provides extensive coverage for the `/calculate-onboarding-targets` FastAPI endpoint with **83 tests** organized into **17 test classes**. The tests validate all aspects of the calorie and nutrition estimation system for user onboarding.

## Test Coverage Summary

### 1. **TestBasicHappyPaths** (3 tests)
Basic successful requests with all three goal types:
- ✅ Minimal lose goal
- ✅ Maintain goal
- ✅ Gain goal

### 2. **TestAgeValidation** (4 tests)
Age boundary and validation testing:
- ✅ Minimum boundary (15 years old - valid)
- ✅ Below minimum (14 years - rejected)
- ✅ Maximum boundary (80 years old - valid)
- ✅ Exceeds maximum (81 years - rejected)

### 3. **TestSexVariations** (3 tests)
Different sex values and their BMR formula implications:
- ✅ Sex: male (uses Mifflin-St Jeor)
- ✅ Sex: female (uses Mifflin-St Jeor)
- ✅ Sex: other (averages male/female BMR)

### 4. **TestBodyFatPercentage** (7 tests)
Body fat percentage handling and BMR formula selection:
- ✅ No body fat → Mifflin-St Jeor formula
- ✅ Body fat provided → Katch-McArdle formula
- ✅ Boundary: 0% body fat (valid)
- ✅ Boundary: 100% body fat (valid)
- ✅ Negative body fat (accepted, unrealistic)
- ✅ Over 100% body fat (accepted, unrealistic)

### 5. **TestActivityLevels** (5 tests)
All activity levels and their NEAT multiplier effects:
- ✅ Sedentary (0.15 multiplier)
- ✅ Lightly active (0.20 multiplier)
- ✅ Moderately active (0.25 multiplier)
- ✅ Very active (0.35 multiplier)
- ✅ Extra active (0.45 multiplier)

### 6. **TestSportVariations** (11 tests)
Sport-specific modifiers and training level combinations:
- ✅ All 6 sports: running, cycling, swimming, strength, team, mixed
- ✅ All 4 training levels: recreational, amateur, competitive, elite
- ✅ No sport with no training days (0 activity kcal)

### 7. **TestTrainingDaysPerWeek** (4 tests)
Training days per week edge cases:
- ✅ 1 training day per week (minimum valid)
- ✅ 7 training days per week (maximum valid)
- ✅ 0 training days (rejected)
- ✅ 8 training days (rejected)

### 8. **TestVO2MaxInfluence** (3 tests)
VO2max optional field and activity calculation impact:
- ✅ No VO2max (base calculations)
- ✅ VO2max provided (scaled calculations)
- ✅ Very high VO2max (capped at 1.5x multiplier)

### 9. **TestRestingHeartRate** (3 tests)
Resting heart rate as optional field:
- ✅ No resting heart rate (accepted)
- ✅ Resting heart rate provided (accepted)
- ✅ Zero resting heart rate (accepted but unrealistic)

### 10. **TestSweatLevels** (5 tests)
Sweat level and impact on daily water goals:
- ✅ Low sweat (0.75x modifier)
- ✅ Moderate sweat (1.00x modifier)
- ✅ Heavy sweat (1.50x modifier)
- ✅ Very heavy sweat (2.00x modifier)
- ✅ Progressive increase in water goals

### 11. **TestMacroCalculations** (4 tests)
Macronutrient distribution by goal:
- ✅ Lose goal: 35% protein, 30% fat, 35% carbs
- ✅ Gain goal: 30% protein, 25% fat, 45% carbs
- ✅ Maintain goal: 30% protein, 30% fat, 40% carbs
- ✅ All macros are positive values

### 12. **TestConfidenceLevels** (3 tests)
Confidence level determination based on optional fields:
- ✅ High confidence: all 3 optional fields provided
- ✅ Medium confidence: 1-2 optional fields provided
- ✅ Low confidence: no optional fields provided

### 13. **TestNotesGeneration** (8 tests)
Notes array generation based on missing/provided fields:
- ✅ Missing body fat warning
- ✅ Missing VO2max warning
- ✅ Missing resting heart rate warning
- ✅ Missing training days warning
- ✅ Missing sport warning
- ✅ Missing training level warning
- ✅ Deficit floor applied warning
- ✅ Always includes "starting estimate" message

### 14. **TestDeficitAndSurplusCalculations** (3 tests)
Deficit/surplus calculations for lose/gain goals:
- ✅ Lose goal: correct deficit calculation (weekly_goal_kg * 7700 / 7)
- ✅ Gain goal: correct surplus calculation (weekly_goal_kg * 7700 / 7)
- ✅ Maintain goal: no deficit or surplus

### 15. **TestBMRFormulas** (4 tests)
BMR formula selection and calculations:
- ✅ Katch-McArdle formula with body fat
- ✅ Mifflin-St Jeor formula without body fat
- ✅ Reasonable BMR range for males (~1400-2100 kcal)
- ✅ Reasonable BMR range for females (~1100-1700 kcal)

### 16. **TestValidationErrors** (7 tests)
Various validation error scenarios:
- ✅ Missing required field: sex
- ✅ Invalid height: 0 cm
- ✅ Invalid height: negative
- ✅ Invalid weight: 0 kg
- ✅ Invalid weight: negative
- ✅ Invalid weekly goal: negative
- ✅ Invalid weekly goal: zero

### 17. **TestEdgeCasesAndIntegration** (7 tests)
Edge cases and integration scenarios:
- ✅ Very light person (45 kg)
- ✅ Very heavy person (150 kg)
- ✅ Very tall person (210 cm)
- ✅ Very short person (145 cm)
- ✅ Response structure contains all required fields
- ✅ Water goal scales with weight
- ✅ TDEE equals sum of all expenditure components

## Running the Tests

### Run all tests:
```bash
uv run pytest tests/test_calculate_onboarding_targets.py -v
```

### Run specific test class:
```bash
uv run pytest tests/test_calculate_onboarding_targets.py::TestBasicHappyPaths -v
```

### Run specific test:
```bash
uv run pytest tests/test_calculate_onboarding_targets.py::TestMacroCalculations::test_macros_lose_goal_high_protein -v
```

### Run with coverage:
```bash
uv run pytest tests/test_calculate_onboarding_targets.py --cov=process_calories --cov-report=html
```

## Test Results
- **Total Tests**: 83
- **Passed**: 83 ✅
- **Failed**: 0
- **Warnings**: 1 (unrelated to this suite)

## Key Test Insights

### BMR Calculation
- **With body fat**: Uses Katch-McArdle formula (more accurate for athletes)
- **Without body fat**: Uses Mifflin-St Jeor formula (age, sex, height, weight based)
- **Sex="other"**: Averages male and female BMR from Mifflin-St Jeor

### Activity Expenditure (TDEE)
Formula: `TDEE = BMR + NEAT + TEF + Daily Activity Kcal`

Where:
- **BMR**: Basal Metabolic Rate
- **NEAT**: Non-Exercise Activity Thermogenesis (based on activity_level)
- **TEF**: Thermic Effect of Food (10% of BMR)
- **Daily Activity Kcal**: Based on sport, training level, and training days per week

### Macro Distribution
- **Lose**: High protein (35%) to preserve muscle during deficit
- **Gain**: High carbs (45%) to support growth and recovery
- **Maintain**: Balanced (30% protein, 30% fat, 40% carbs)

### Water Goals
Formula: `Daily Water = (weight_kg * 35) + (training_days * 500/7) * sweat_modifier`

### Confidence Levels
- **High**: All optional fields (body_fat_pct, resting_hr, vo2max)
- **Medium**: 1-2 optional fields
- **Low**: No optional fields

## Edge Case Handling

### Safe Deficit Floor
When requesting a lose goal with excessive weekly_goal_kg:
- If calculated deficit would go below BMR, the intake_target is set to BMR
- A warning note is added: "Requested deficit exceeds safe limit..."

### Weekly Goal Validation
- Must be `> 0` for all goals (enforced by Field(gt=0))
- Used to calculate daily deficit/surplus

### Age Validation
- Minimum: 15 years (checked via model_validator)
- Maximum: 80 years (checked via model_validator)
- Uses: `int((date.today() - date_of_birth).days / 365.25)`

## Integration Considerations

1. **Sport without training level**: Defaults to "recreational" estimates
2. **Training level without sport**: Won't affect calculation (ignored if no sport)
3. **High VO2max values**: Capped at 1.5x multiplier for activity scaling
4. **No training days**: Activity expenditure is excluded from TDEE
5. **Sex="other" logic**: Currently only used for averaging male/female BMR when no body_fat_pct

## Notes Generation Strategy

The response always includes:
1. Warnings for any missing optional fields (body_fat%, resting_hr, vo2max)
2. Warnings for missing sport/training configuration
3. BMR floor warning if deficit exceeds safe limit
4. Standard "starting estimate" disclaimer message

## Future Enhancement Ideas

Possible test additions:
- [ ] Parametrized tests for all sport/training level combinations
- [ ] Round-trip tests (input → response → re-input)
- [ ] Performance benchmarks for bulk requests
- [ ] Cross-validation with other BMR calculators
- [ ] Historical accuracy tracking over 14+ days

