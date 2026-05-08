# Project Structure

## Root

```
linden_server/
├── main.py                        # FastAPI entry point; registers routers, Logfire, runs startup tasks
├── auth.py                        # Supabase JWT auth dependency
├── db.py                          # Supabase client setup
├── log_events.py                  # Structured event logging helpers
├── openrouter.py                  # OpenRouter LLM client wrapper
├── calorie_estimation_utils.py    # Shared calorie math utilities
├── process_calories.py            # POST /process-calories and POST /calculate-onboarding-targets
├── pyproject.toml                 # Dependencies and Python version
├── uv.lock                        # Pinned dependency lockfile
├── Dockerfile / docker-compose.yml
├── deploy.sh / push_docr.sh
├── Makefile
└── test_main.http                 # Manual HTTP scratch file
```

## calories/

Main nutrition processing module.

```
calories/
├── models.py                      # Top-level Pydantic models (ProcessNoteRequest, ComposedNutriResponse, etc.)
├── prompts.py                     # Shared LLM prompt templates
├── router.py                      # Legacy POST /calories/process-note router (deprecated)
├── service.py                     # Legacy service entrypoint (deprecated)
├── _agent_base.py                 # Shared base class for all agents
│
├── process_note/                  # Current process-note pipeline
│   ├── router.py                  # POST /calories/process-note (active)
│   ├── service.py                 # Orchestrates the full pipeline
│   ├── models.py                  # ParsedNote and related pipeline models
│   └── adapters.py                # Input/output adapters between pipeline stages
│
├── food/                          # Food item processing
│   ├── models.py                  # FoodItem, NormedEstimate, PortionEstimate, etc.
│   └── pipeline.py                # Food parsing and estimation pipeline
│
├── intake/                        # Intake tracking
│   ├── models.py                  # Intake-specific models
│   └── pipeline.py                # Intake pipeline
│
├── water/                         # Water intake processing
│   ├── models.py                  # WaterEntry models
│   └── pipeline.py                # Water parsing pipeline
│
├── workout/                       # Workout processing
│   ├── models.py                  # SessionType, ParsedExercise, CalorieEstimate, RecoveryDelta, WorkoutAgentFinalResponse
│   ├── pipeline.py                # Workout pipeline orchestration
│   ├── pipeline_models.py         # Internal pipeline state models
│   ├── agent.py                   # Primary workout agent
│   ├── fallback_agent.py          # Fallback model agent
│   ├── training_extraction_agent.py
│   ├── checkin_extraction_agent.py
│   ├── session_classifier.py      # Workout session type classification
│   ├── tools.py                   # LLM tool definitions for workout agents
│   ├── constants.py
│   └── workout_consts.py
│
├── singular_agent.py              # Agent for single food items
├── compound_agent.py              # Agent for compound/multi-ingredient meals
├── restaurant_agent.py            # Agent for restaurant menu items
├── brand_agent.py                 # Agent for branded/packaged food products
├── infer_agent.py                 # Inference agent for ambiguous inputs
├── intake_agent.py                # Agent for intake classification
└── water_agent.py                 # Agent for water intake
```

## models/

Shared domain models.

```
models/
└── user.py                        # User model (mirrors linden_public.users), AccountStatus enum
```

## notes/

Voice note transcription.

```
notes/
├── router.py                      # POST /notes/voice (transcription endpoint)
├── service.py                     # Transcription service
├── audio.py                       # Audio processing helpers
└── models.py                      # Note request/response models
```

## issues/

In-app issue/feedback reporting.

```
issues/
├── router.py                      # POST /issues
├── service.py                     # Issue handling logic
└── models.py                      # IssueReport models
```

## revenuecat/

Subscription webhook handling.

```
revenuecat/
├── router.py                      # POST /revenuecat/webhook
├── service.py                     # Webhook event handler
├── security.py                    # Signature verification
└── models.py                      # RevenueCatWebhookPayload, RevenueCatEvent, RevenueCatEventType
```

## eval/

Evaluation framework.

```
eval/
├── models.py                      # FoodLogInput/Output, MacroGroundTruth, MacroTolerance, CaseMetadata
├── runner.py                      # Pipeline eval runner
├── datasets.py                    # Dataset loaders
├── evaluators.py                  # Metric evaluators
├── agent_models.py                # Agent eval models
├── agent_runner.py                # Agent eval runner
├── agent_datasets.py              # Agent eval dataset loaders
├── agent_evaluators.py            # Agent eval metric evaluators
├── data/                          # Ground-truth YAML test cases + NutriBench raw data
└── legacy/                        # Older eval scripts (download, generate, prompt adaptation)
```

## tests/

```
tests/
├── conftest.py
├── entries.py                     # Shared test fixtures
├── test_process_note.py
├── test_process_note_v2_pipeline.py
├── test_agent_evals.py
├── test_process_voice_note.py
├── test_process_calories.py
├── test_calculate_onboarding_targets.py
├── test_estimate_calories_cold.py
├── test_issues.py
├── test_openrouter.py
└── test_schema.py
```

## docs/

```
docs/
├── calculate-onboarding-targets.md
└── issues.md
```
