# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

A FastAPI server managed with `uv`.

## Commands

```bash
# Install dependencies
uv sync

# Run the development server
uv run uvicorn main:app --reload

# Add a dependency
uv add <package>
```

The server runs at `http://127.0.0.1:8000`. Interactive API docs are available at `/docs`.

## Architecture

- `main.py` — FastAPI entry point; registers routers, Logfire instrumentation, and runs `ensure_embeddings_backfilled()` on startup
- `test_main.http` — HTTP scratch file for manual endpoint testing (JetBrains/VS Code REST client)
- Dependencies and Python version are declared in `pyproject.toml`; `uv.lock` pins exact versions

## Modules

### calories/
- `router.py` — `POST /calories/process-note` — main nutrition entry point; auth-gated
- `service.py` — `process_note()` service function
- `models.py` — Pydantic models: `ProcessNoteRequest`, `FoodNutriResponse`, `WorkoutNutriResponse`, `WaterNutriResponse`, `ComposedNutriResponse`, plus internal pipeline models (`ParsedNote`, `NormedEstimate`, `PortionEstimate`, etc.)
- `workout/` — Workout-specific logic
  - `models.py` — `SessionType`, `ParsedExercise`, `CalorieEstimate`, `RecoveryDelta`, `WorkoutAgentFinalResponse`
  - `session_classifier.py` — workout classification logic

### models/
- `user.py` — `User` (mirrors `linden_public.users` table), `AccountStatus` enum (`free`, `premium`, `cancelled`, `paused`, `billing_issue`, `expired`)

### revenuecat/
- `router.py` — `POST /revenuecat/webhook`; verifies signature, dispatches background handler
- `models.py` — `RevenueCatWebhookPayload`, `RevenueCatEvent`, `RevenueCatEventType`

### process_calories.py
- `POST /process-calories` — BMR/TDEE estimation from daily log data (`ProcessCaloriesRequest` → `ProcessCaloriesResponse`)
- `POST /calculate-onboarding-targets` — Initial calorie & macro targets for new users (`OnboardingTargetsRequest` → `OnboardingTargetsResponse`)

### eval/
- Evaluation framework with ground-truth test cases
- `models.py` — `FoodLogInput/Output`, `MacroGroundTruth`, `MacroTolerance`, `CaseMetadata`, `NutribenchRecord`

## Key Data Flow

1. User logs food/workout text → `POST /calories/process-note`
2. `ProcessNoteRequest` parsed into `ParsedNote` (separates food items, workout, water, edits)
3. Each component runs through its sub-pipeline → returns `ComposedNutriResponse`
4. Workout path: `ParsedExercise` → `CalorieEstimate` + `RecoveryDelta` → `WorkoutNutriResponse`

## Database

- Supabase (Postgres); user table is `linden_public.users`
- Auth via Supabase `auth.users` — `User.id` is a 1-to-1 FK
- RevenueCat manages subscription state; synced via webhook into `User.account_status`