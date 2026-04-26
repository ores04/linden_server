# AGENTS.md

## Project snapshot
- FastAPI app managed with `uv`; the main entrypoint is `main.py`.
- `main.py` mounts three router modules: `calories.router` at `/calories`, `revenuecat.router` at `/revenuecat`, and `process_calories.router` at root-level paths.
- `main.py` also uses a FastAPI lifespan hook to run `ensure_embeddings_backfilled()` from `calories/workout/constants.py` on startup.
- Root `/` and `/hello/{name}` are lightweight smoke endpoints; the real product logic lives in the routers.

## Core architecture to keep in mind
- `calories/service.py` orchestrates `parse_note()` with an edit-delta fast path and parallel fan-out to food/water/workout handlers (`asyncio.gather`), including per-item error isolation for food components.
- `calories/models.py` defines the public response union; `NutriResponse` is discriminated by `type` (`food`, `workout`, `water`).
- `process_calories.py` owns root-level estimation endpoints (`/process-calories`, `/calculate-onboarding-targets`) with their request/response Pydantic models in the same module.
- `revenuecat/service.py` handles webhook payloads in a background task and updates `linden_public.users` through Supabase.
- `log_events.py` is the canonical structured logging path for state transitions, LLM calls, tool calls, and errors.

## Commands developers actually use
```bash
uv sync
uv run uvicorn main:app --reload
uv run pytest
uv run pytest tests/test_process_calories.py -x
uv run pytest tests/test_calculate_onboarding_targets.py -x
uv run pytest -m integration -k "food" -x
uv run pytest -m integration -k "workout" -x
uv run pytest -m integration -k "drink" -x
```
- `test_main.http` is the scratchpad for manual REST-client testing against local endpoints.

## Repo-specific conventions
- Keep LLM I/O behind `openrouter.py`; Gemini Flash Lite requests use `JSON_FORMAT`, while Perplexity Sonar is prose-only.
- When changing prompt text in `calories/prompts.py`, keep the matching Pydantic models and schema expectations in sync.
- `process_calories.py` keeps request/response models next to handlers; if you change endpoint fields or literal enums (for example `bmr_formula` values), update the direct endpoint tests in `tests/test_process_calories.py` and `tests/test_calculate_onboarding_targets.py`.
- Integration coverage is intentionally broad and expensive: `tests/test_process_note.py` makes real OpenRouter calls and is marked `integration`.
- `tests/test_schema.py` is the lighter structural suite; it skips unless `OPENROUTER_API_KEY` is available.
- `tests/conftest.py` stubs env vars and Supabase before importing app modules; new import-time config should stay test-friendly.
- The workout agent in `calories/workout/agent.py` is tool-driven: it may call `calculate_hr_calories`, `calculate_volume_calories`, `calculate_met_calories_running`, or `calculate_met_calories` before returning JSON.

## External integration boundaries
- `db.py` loads `.env` and creates the Supabase client server-side; keep service-role secrets out of client-facing code.
- `auth.get_current_user()` depends on Supabase bearer-token validation and is used as the auth gate for calorie routes.
- `process_calories.py` routes currently have no auth dependency; treat them as public API surface unless route-level auth is explicitly added.
- RevenueCat webhook verification happens in `revenuecat.security.verify_revenuecat_webhook`; the route should acknowledge quickly and defer processing.

## Editing guidance for this repo
- Prefer small, local changes that preserve the current module layout (`main.py` + feature folders).
- If you change a response field, route path, or event name, update the tests that assert it explicitly.
- If you change onboarding-target behavior or payload fields, keep `docs/calculate-onboarding-targets.md` in sync with the API contract.
- For manual verification, run the smallest relevant pytest target first before the full integration marker.

