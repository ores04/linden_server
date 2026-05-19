# Workout Scoring Implementation Guide

This document is an implementation brief for the agent that will turn the current
workout scoring prototype into frontend-ready sport and workout values.

The current system can estimate workout calories and can create an async workout
score job. The missing work is mostly around calibration, persistence, API
contracts, historical state, and frontend-safe semantics.

## 1. Current State

### 1.1 Main workout flow

The canonical v2 entrypoint is:

- `POST /v2/calories/process-note`
- Route: `calories/process_note/router.py`
- Service: `calories/process_note/service.py`
- Workout pipeline: `calories/workout/pipeline.py`

The flow today is:

1. Intake agent extracts a workout string from a note.
2. `run_workout_pipeline()` classifies the session.
3. Training sessions run `extract_training_data()`.
4. Calories are calculated with deterministic fallbacks:
   - heart rate and duration
   - volume load
   - MET fallback
   - LLM fallback
5. If an authenticated user and training extraction exist, a workout score job is created.
6. The score job runs in the background and writes a raw result to Supabase.
7. Frontend can poll `GET /v2/calories/workout-score-jobs/{job_id}`.

### 1.2 Important existing files

- `calories/workout/pipeline.py`
  - Orchestrates classification, extraction, calories, and score job creation.
- `calories/workout/pipeline_models.py`
  - Public v2 workout response.
  - Includes `score_job_id`, `training_extraction`, and `checkin_extraction`.
- `calories/workout/training_extraction_agent.py`
  - Extracts duration, HR, distance, RPE, exercises, and confidence metadata.
- `calories/workout/calorie_calculator.py`
  - Deterministic calorie estimation from extracted workout data.
- `calories/workout/score_service.py`
  - Creates score jobs, processes jobs, matches exercises, and calculates score output.
- `calories/workout/score_models.py`
  - Score job and workout score Pydantic models.
- `engine/exercises/*.py`
  - Exercise registry definitions.
- `engine/scoring/load.py`
  - Raw load calculation and bucket distribution.
- `engine/scoring/decay.py`
  - Decay helpers exist, but are not wired into user state.
- `engine/scoring/intensity.py`
  - Intensity helpers exist, but are not wired into load scoring.
- `engine/scoring/models.py`
  - `BucketScores`, freshness, and readiness models.
- `migrations/workout_score_jobs.sql`
  - Existing async score job table.

### 1.3 What is currently usable in the frontend

The frontend can show these values now:

- workout calorie range
- calorie method and confidence
- recovery protein and recovery carbs
- basic HR zone minutes when HR exists or is inferred
- session type
- score job status
- raw score job result once complete

### 1.4 What is not ready yet

Do not treat the current score job result as a production readiness metric.

Reasons:

- Load is raw mechanical load, not normalized.
- Freshness is calculated as `100 - raw_load`.
- No user historical load state is used.
- Existing decay helpers are not connected to persisted user load.
- The result response is exposed as `dict[str, Any]`.
- Exercise matching is substring-based and fragile.
- Intensity, RPE, and estimated 1RM helpers are not integrated into scoring.
- There is no "latest readiness dashboard" endpoint.

## 2. Product Goal

Build a backend system that can calculate, persist, and expose frontend-ready
workout values after a user logs training.

The frontend should eventually be able to show:

- workout calories
- recovery carbs and protein
- session type
- matched and skipped exercises
- per-bucket load
- per-bucket freshness
- per-bucket recovery labels
- overall readiness
- confidence
- ambiguity warnings
- current user load state
- latest score summary without needing a specific job id

The scoring system should support this mental model:

- Every workout adds load to movement buckets.
- Load is normalized to frontend-safe 0-100-ish score units.
- Existing load decays over time.
- Readiness is calculated from decayed load plus the new workout.
- Confidence explains how much the UI should trust the score.

## 3. Non-goals

Do not try to solve all sports science in one pass.

Avoid:

- Building a full training plan engine.
- Building injury diagnosis.
- Building per-user machine learning calibration.
- Rewriting the calorie estimation pipeline.
- Replacing the existing v2 process-note flow.
- Removing legacy endpoints.

The first implementation should make the current architecture product-safe and
frontend-ready.

## 4. Implementation Phases

### Phase 1: Define stable scoring semantics

Create a small scoring contract before changing persistence.

Add or update models in `calories/workout/score_models.py`.

Recommended model structure:

```python
class WorkoutScoreBucketState(BaseModel):
    load: float
    freshness: float
    label: Literal["fresh", "moderate", "loaded", "fatigued"]
    recovery_hours_estimate: float | None = None


class WorkoutScoreResult(BaseModel):
    matched_exercises: list[MatchedExerciseScore]
    skipped_exercises: list[SkippedExerciseScore]
    bucket_load_delta: dict[str, float]
    bucket_load_state: dict[str, WorkoutScoreBucketState]
    cns_modifier: float
    readiness: float
    confidence: float
    ambiguity_flags: list[str] = Field(default_factory=list)
    generated_at: datetime
    score_version: str
```

Implementation notes:

- Keep `matched_exercises` and `skipped_exercises`.
- Rename or supplement raw `bucket_scores` so the frontend knows which values
  are deltas and which values are current state.
- Add `score_version`, for example `"workout-score-v1"`.
- Add `generated_at`.
- Avoid returning raw internal-only values without labels.

Acceptance criteria:

- `WorkoutScoreJobStatusResponse.result` is typed as `WorkoutScoreResult | None`.
- Tests assert the exact public shape.
- Existing tests that use fake dict results are updated.

### Phase 2: Normalize bucket load

The current scoring code turns raw mechanical load into bucket load directly.
This makes `100 - load` unusable for frontend freshness.

Add a normalization layer in `engine/scoring/load.py` or a new module such as
`engine/scoring/normalization.py`.

Recommended first-pass approach:

```python
BUCKET_LOAD_SCALE = {
    "posterior": 2500.0,
    "quad_knee": 2500.0,
    "upper_front": 1800.0,
    "upper_back": 1800.0,
    "cns": 1200.0,
}

def normalize_bucket_load(bucket: str, muscle_load: float) -> float:
    scale = BUCKET_LOAD_SCALE.get(bucket, 2500.0)
    return min(100.0, (muscle_load / scale) * 100.0)
```

This is intentionally simple. It gives the product a stable first version while
leaving room for future calibration.

Important:

- Keep raw load available for debugging.
- Use normalized values for readiness/freshness.
- Document the scale constants in comments.
- Add tests for normal, very small, and very large loads.

Acceptance criteria:

- A normal strength workout no longer instantly clamps every bucket freshness to `0`.
- Bucket freshness values are stable between `0` and `100`.
- Raw load and normalized load are not confused in API names.

### Phase 3: Integrate intensity

`engine/scoring/intensity.py` currently exists but is not used by scoring.

Wire intensity into load calculation for weighted exercises:

1. For weighted exercises with reps and weight:
   - Estimate 1RM with `estimate_1rm()`.
   - Calculate relative intensity.
   - Apply `adjusted_load_for_intensity()`.
2. For bodyweight, time, and distance exercises:
   - Use RPE-based modifier initially.
   - Example: RPE 9 or 10 increases load by 10 to 20 percent.
3. Include intensity metadata in `MatchedExerciseScore`.

Suggested fields:

```python
relative_intensity: float | None = None
intensity_modifier: float | None = None
```

Acceptance criteria:

- Two workouts with the same volume but different RPE can produce different load.
- Heavy low-rep work and light easy work no longer look too similar.
- Tests cover RPE and intensity behavior.

### Phase 4: Persist user load state

Add a migration for current user workout state.

Recommended table:

```sql
create table if not exists linden_public.workout_load_state (
  user_id uuid primary key,
  posterior double precision not null default 0,
  quad_knee double precision not null default 0,
  upper_front double precision not null default 0,
  upper_back double precision not null default 0,
  cns double precision not null default 0,
  last_updated_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
```

Optional but recommended:

```sql
create table if not exists linden_public.workout_score_events (
  id uuid primary key,
  user_id uuid not null,
  workout_score_job_id uuid references linden_public.workout_score_jobs(id),
  bucket_load_delta jsonb not null,
  bucket_load_state_before jsonb not null,
  bucket_load_state_after jsonb not null,
  readiness_before double precision,
  readiness_after double precision,
  score_version text not null,
  created_at timestamptz not null default now()
);
```

Why both tables:

- `workout_load_state` gives fast dashboard reads.
- `workout_score_events` gives history, debugging, and future charts.

Implementation notes:

- Add a new migration file, for example:
  - `migrations/workout_load_state.sql`
- Keep service-role writes server-side through `supabase_admin`.
- Do not put service role secrets in client-facing code.

Acceptance criteria:

- Processing a score job reads prior state.
- It decays prior state based on elapsed hours.
- It adds the new normalized bucket load.
- It saves the updated state.
- It writes an event row for auditability.

### Phase 5: Wire decay into job processing

Use `engine/scoring/decay.py` during score job processing.

Current job processing:

1. Fetch job.
2. Validate training extraction.
3. Calculate score from one workout.
4. Write result to job row.

Target job processing:

1. Fetch job.
2. Validate training extraction.
3. Calculate normalized bucket load delta for this workout.
4. Fetch current `workout_load_state` for user.
5. Apply decay from `last_updated_at` to now.
6. Add new workout load delta.
7. Calculate freshness and readiness from updated state.
8. Save updated state.
9. Insert score event.
10. Write typed result to job row.

Important concurrency note:

- Two workout jobs for the same user could process at the same time.
- Use a database transaction or a row-level lock if available.
- If Supabase client transaction support is limited, implement a Postgres RPC
  later. For v1, document the race and use update order carefully.

Acceptance criteria:

- Readiness changes based on previous workouts.
- Waiting hours between workouts improves freshness because decay is applied.
- Unit tests cover no existing state, existing state, and elapsed time decay.

### Phase 6: Add frontend dashboard endpoints

The frontend should not need to know the latest job id to show current readiness.

Add endpoints under `/v2/calories`.

Recommended endpoints:

```http
GET /v2/calories/workout-load-state
GET /v2/calories/workout-score-events?limit=20
```

Response for `GET /v2/calories/workout-load-state`:

```json
{
  "bucket_load_state": {
    "posterior": {"load": 42.1, "freshness": 57.9, "label": "moderate"},
    "quad_knee": {"load": 64.4, "freshness": 35.6, "label": "loaded"},
    "upper_front": {"load": 12.0, "freshness": 88.0, "label": "fresh"},
    "upper_back": {"load": 25.5, "freshness": 74.5, "label": "fresh"},
    "cns": {"load": 38.0, "freshness": 62.0, "label": "moderate"}
  },
  "readiness": 67.2,
  "confidence": 0.81,
  "last_updated_at": "2026-05-19T12:00:00Z",
  "score_version": "workout-score-v1"
}
```

Response for `GET /v2/calories/workout-score-events?limit=20`:

```json
{
  "events": [
    {
      "id": "uuid",
      "workout_score_job_id": "uuid",
      "created_at": "2026-05-19T12:00:00Z",
      "readiness_before": 78.0,
      "readiness_after": 67.2,
      "bucket_load_delta": {
        "posterior": 10.0,
        "quad_knee": 25.0,
        "upper_front": 0.0,
        "upper_back": 3.0,
        "cns": 6.0
      }
    }
  ]
}
```

Acceptance criteria:

- Endpoints use `get_current_user`.
- Users can only read their own state and events.
- Tests cover auth and ownership.
- Frontend can render a current dashboard with one request.

### Phase 7: Improve exercise matching and registry coverage

The current fuzzy matcher is pure exact or substring matching.

First-pass improvements:

- Add more aliases for common extracted names.
- Add missing common exercises used in user logs.
- Add tests for common abbreviations:
  - BSS
  - DB row
  - kettlebell swing
  - push-up
  - assault bike
  - burpee
  - incline bench
  - dead bug or core work if needed
- Track skipped exercises in result and expose them clearly.

Optional later improvement:

- Add a deterministic alias normalization function before fuzzy matching.
- Add token-based matching.
- Avoid semantic LLM matching inside score job unless the product accepts extra latency and cost.

Acceptance criteria:

- Common workout notes produce mostly matched exercises.
- Skipped exercise reasons are user-safe.
- Confidence drops when many exercises are skipped.

### Phase 8: Confidence and ambiguity rules

Confidence should be meaningful for the UI.

Recommended scoring:

- Start with extraction confidence average.
- Penalize skipped exercises.
- Penalize missing weight, reps, duration, distance, or RPE depending on exercise type.
- Penalize ambiguous session type.
- Penalize inferred-only values.

Example:

```python
matched_ratio = matched_count / total_exercises
base_confidence = average_extracted_field_confidence
confidence = base_confidence * (0.5 + 0.5 * matched_ratio)
```

UI labels:

- `>= 0.80`: high confidence
- `>= 0.55`: medium confidence
- `< 0.55`: low confidence

Acceptance criteria:

- Confidence decreases when exercises are skipped.
- Confidence decreases when key fields are inferred or missing.
- Tests cover high, medium, and low confidence.

### Phase 9: Connect check-ins to readiness carefully

Check-ins currently extract sleep, mood, energy, fatigue, soreness, and injury
flags, but they do not affect load state.

Do not mix this into the first score-state implementation unless the product
needs it immediately.

Recommended v1:

- Keep check-ins separate.
- Store or return check-in extraction as-is.
- Do not mutate physical load buckets based on subjective check-ins yet.

Recommended v2:

- Add a separate subjective readiness modifier.
- Keep objective load freshness and subjective readiness visibly separate.

Acceptance criteria for v1:

- Check-ins do not create score jobs.
- Check-ins do not mutate `workout_load_state`.
- Frontend can still display check-in extraction if desired.

## 5. Suggested Backend File Changes

Likely new files:

- `engine/scoring/normalization.py`
- `calories/workout/load_state_models.py`
- `calories/workout/load_state_service.py`
- `calories/workout/load_state_router.py`
- `migrations/workout_load_state.sql`

Likely changed files:

- `main.py`
  - Include new load state router.
- `calories/workout/score_models.py`
  - Type score result and bucket state.
- `calories/workout/score_service.py`
  - Use normalized load, decay, persistence, and event writes.
- `engine/scoring/load.py`
  - Optionally expose raw and adjusted load details.
- `engine/scoring/intensity.py`
  - Reuse existing helpers from score service.
- `engine/exercises/*.py`
  - Add aliases and missing exercises.
- `tests/test_workout_pipeline_redesign.py`
  - Update score job expectations.
- Add new tests for load state service and router.

## 6. Testing Plan

Run the smallest relevant tests first.

Recommended test additions:

- `engine/tests/test_normalization.py`
- `engine/tests/test_intensity.py`
  - Extend existing coverage if needed.
- `tests/test_workout_load_state.py`
- `tests/test_workout_score_events.py`
- Extend `tests/test_workout_pipeline_redesign.py`

Important test cases:

1. Score job with no prior load state creates state.
2. Score job with prior state applies decay before adding new load.
3. Score job writes event row.
4. Score job returns typed result.
5. Dashboard endpoint returns authenticated user's state.
6. Dashboard endpoint does not expose another user's state.
7. Confidence drops when exercises are skipped.
8. Normalized bucket load is bounded and frontend-safe.
9. Readiness is not always zero after a normal workout.
10. Check-in does not create or mutate score state.

Suggested commands:

```bash
uv run pytest engine/tests/test_load.py -x
uv run pytest engine/tests/test_intensity.py -x
uv run pytest tests/test_workout_pipeline_redesign.py -x
uv run pytest tests/test_workout_load_state.py -x
uv run pytest tests/test_process_note_v2_pipeline.py -x
```

Run broader tests only after the focused suite passes:

```bash
uv run pytest
```

## 7. Migration and Deployment Notes

Before deploying:

- Apply `migrations/workout_load_state.sql`.
- Confirm `workout_score_jobs` exists in `linden_public`.
- Confirm service-role Supabase client can insert and update the new tables.
- Confirm frontend has a polling strategy for score jobs and a dashboard request
  for current readiness.

Backfill:

- No required backfill for v1.
- Existing users can start with empty load state.
- If historical notes should influence readiness, add a separate explicit backfill
  job later.

Rollback:

- The new endpoints can be hidden from frontend without affecting calories.
- The score job result shape change is the main compatibility risk.
- If frontend already consumes `result` as an untyped dict, coordinate release.

## 8. Frontend Contract Guidance

Frontend should treat these fields as stable once implemented:

- `readiness`: number from `0` to `100`
- `bucket_load_state`: object with five buckets
- each bucket:
  - `load`: number from `0` to `100`
  - `freshness`: number from `0` to `100`
  - `label`: `fresh`, `moderate`, `loaded`, or `fatigued`
- `confidence`: number from `0` to `1`
- `matched_exercises`
- `skipped_exercises`
- `ambiguity_flags`
- `score_version`

Recommended UI labels:

| Freshness | Label | UI meaning |
|---:|---|---|
| 80 to 100 | fresh | Ready |
| 55 to 79 | moderate | Some load |
| 30 to 54 | loaded | Train carefully |
| 0 to 29 | fatigued | Recovery priority |

Frontend should show low confidence states explicitly, for example:

- "Some workout details were inferred."
- "Some exercises could not be matched."
- "Score may improve if you add sets, reps, weight, duration, or RPE."

## 9. Mermaid Flow Graph

Use this graph in the final Notion documentation, and update it if the
implementation differs.

```mermaid
flowchart TD
    A["User logs note"] --> B["POST /v2/calories/process-note"]
    B --> C["Intake pipeline extracts workout text"]
    C --> D["Workout session classifier"]
    D --> E{"Training session?"}
    E -- "No, check-in/rest" --> F["Return check-in or zero active workout response"]
    E -- "Yes" --> G["Training extraction agent"]
    G --> H["Deterministic calorie calculation"]
    H --> I["Create workout score job"]
    I --> J["Return workout response with score_job_id"]
    J --> K["Frontend polls score job"]
    I --> L["Background score processor"]
    L --> M["Match exercises in registry"]
    M --> N["Calculate raw load and intensity-adjusted load"]
    N --> O["Normalize bucket load delta"]
    O --> P["Fetch user's current workout_load_state"]
    P --> Q["Apply decay since last update"]
    Q --> R["Add new bucket load delta"]
    R --> S["Calculate freshness, labels, and readiness"]
    S --> T["Persist updated workout_load_state"]
    S --> U["Insert workout_score_event"]
    S --> V["Mark workout_score_job complete with typed result"]
    V --> K
    T --> W["GET /v2/calories/workout-load-state"]
    U --> X["GET /v2/calories/workout-score-events"]
```

## 10. Final Agent Checklist

The implementing agent should complete these in order:

- [ ] Read this guide and inspect the current code paths.
- [ ] Define typed score result models.
- [ ] Add normalized bucket load.
- [ ] Wire intensity into scoring.
- [ ] Add load state and score event migrations.
- [ ] Add load state service functions.
- [ ] Update score job processing to use decay and persistence.
- [ ] Add dashboard and score event endpoints.
- [ ] Improve exercise aliases and matching tests.
- [ ] Add confidence and ambiguity behavior.
- [ ] Add focused tests and run them.
- [ ] Update API documentation if response shapes change.
- [ ] Document the final implemented flow in Notion.
- [ ] Include the Mermaid graph from this file in the Notion page, updated to
      match the final implementation.

## 11. Required Final Notion Documentation

The last act of the implementing agent must be to create or update a Notion page
that documents the completed workout scoring flow.

The Notion page should include:

- Purpose of the workout scoring system.
- User-facing values produced.
- Backend endpoints.
- Database tables.
- Score job lifecycle.
- Load normalization strategy.
- Decay strategy.
- Confidence rules.
- Known limitations.
- Follow-up work.
- Mermaid graph showing the final flow.

Suggested Notion page title:

```text
Workout Scoring Flow and Frontend Readiness Values
```

Suggested Notion sections:

1. Overview
2. User Flow
3. Backend Flow
4. Data Model
5. Scoring Semantics
6. Frontend Contract
7. Mermaid Flow Diagram
8. Tests and Verification
9. Known Limitations
10. Follow-up Work

Do not mark the implementation complete until the Notion page exists and the
Mermaid graph reflects the final shipped code.
