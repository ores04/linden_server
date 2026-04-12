# AGENTS.md

## Project snapshot
- FastAPI app managed with `uv`; the main entrypoint is `main.py`.
- `main.py` mounts two router modules: `calories.router` at `/calories` and `revenuecat.router` at `/revenuecat`.
- `main.py` also uses a FastAPI lifespan hook to run `ensure_embeddings_backfilled()` from `calories/workout/constants.py` on startup.
- Root `/` and `/hello/{name}` are lightweight smoke endpoints; the real product logic lives in the routers.

## Core architecture to keep in mind
- `calories/service.py` is a state machine: classify → food infer/determine/search/extract, or route to workout/water handlers.
- `calories/models.py` defines the public response union; `NutriResponse` is discriminated by `type` (`food`, `workout`, `water`).
- `revenuecat/service.py` handles webhook payloads in a background task and updates `linden_public.users` through Supabase.
- `log_events.py` is the canonical structured logging path for state transitions, LLM calls, tool calls, and errors.

## Commands developers actually use
```bash
uv sync
uv run uvicorn main:app --reload
uv run pytest
uv run pytest -m integration -k "food" -x
uv run pytest -m integration -k "workout" -x
uv run pytest -m integration -k "drink" -x
```
- `test_main.http` is the scratchpad for manual REST-client testing against local endpoints.

## Repo-specific conventions
- Keep LLM I/O behind `openrouter.py`; Gemini Flash Lite requests use `JSON_FORMAT`, while Perplexity Sonar is prose-only.
- When changing prompt text in `calories/prompts.py`, keep the matching Pydantic models and schema expectations in sync.
- Integration coverage is intentionally broad and expensive: `tests/test_process_note.py` makes real OpenRouter calls and is marked `integration`.
- `tests/test_schema.py` is the lighter structural suite; it skips unless `OPENROUTER_API_KEY` is available.
- `tests/conftest.py` stubs env vars and Supabase before importing app modules; new import-time config should stay test-friendly.
- The workout agent in `calories/workout/agent.py` is tool-driven: it may call `calculate_hr_calories`, `calculate_volume_calories`, `calculate_met_calories_running`, or `calculate_met_calories` before returning JSON.

## External integration boundaries
- `db.py` loads `.env` and creates the Supabase client server-side; keep service-role secrets out of client-facing code.
- `auth.get_current_user()` depends on Supabase bearer-token validation and is used as the auth gate for calorie routes.
- RevenueCat webhook verification happens in `revenuecat.security.verify_revenuecat_webhook`; the route should acknowledge quickly and defer processing.

## Editing guidance for this repo
- Prefer small, local changes that preserve the current module layout (`main.py` + feature folders).
- If you change a response field, route path, or event name, update the tests that assert it explicitly.
- For manual verification, run the smallest relevant pytest target first before the full integration marker.

