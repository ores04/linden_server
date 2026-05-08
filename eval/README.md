# Eval Harness

Evaluation framework for the German food-logging AI pipeline, built on [`pydantic-evals`](https://ai.pydantic.dev/evals/).

---

## Directory Structure

```
eval/
├── __init__.py
├── models.py           # Pydantic I/O and metadata models
├── evaluators.py       # Scoring logic (3 evaluators)
├── datasets.py         # Case loading and dataset assembly
├── runner.py           # Entry point — runs the eval suite
├── generate_cases.py   # LLM-powered case generation from NutriBench
├── prompts/
│   └── adapt_prompts.py
├── data/
│   ├── cases_a.yaml    # Hand-curated seed cases per category
│   ├── cases_b.yaml
│   ├── cases_c.yaml
│   ├── cases_d.yaml
│   ├── cases_e.yaml
│   ├── cases_f.yaml
│   ├── cases_pending.yaml   # Generated cases (needs macro lookup)
│   └── nutribench_raw.jsonl # Source dataset (~1000 meal descriptions)
└── results/
    └── latest.json     # Most recent eval output
```

---

## Core pydantic-evals Primitives

| Class | Role |
|---|---|
| `Case[Input, Output, Metadata]` | Single test case with inputs, optional expected output, metadata, and per-case evaluators |
| `Dataset[Input, Output, Metadata]` | Container for cases; holds dataset-level evaluators |
| `Evaluator[Input, Output, Metadata]` | Base class for scoring logic |
| `EvaluatorContext[Input, Output, Metadata]` | Passed to every evaluator; exposes `.inputs`, `.output`, `.metadata` |
| `EvaluationReason` | Return type with `.value: float` (0.0–1.0) and `.reason: str` |
| `LLMJudge` | Built-in evaluator that scores output via an LLM rubric |

---

## Models (`eval/models.py`)

### Pipeline I/O

```python
class FoodLogInput(BaseModel):
    text: str                    # The food log entry (German)
    previous_text: str | None    # Prior entry, for edit scenarios (category E)

class FoodLogOutput(BaseModel):
    kcal: float
    carbs_g: float
    fat_g: float
    protein_g: float
    route_used: Literal["infer_agent", "determine_agent", "search_agent", "clarify"]
    portion_assumptions: dict[str, str]  # food item → assumed quantity
    confidence: float
```

### Case Metadata

```python
class MacroGroundTruth(BaseModel):
    kcal: float
    carbs_g: float
    fat_g: float
    protein_g: float

class MacroTolerance(BaseModel):
    kcal: float = 30.0      # Default tight tolerances
    carbs_g: float = 5.0
    fat_g: float = 3.0
    protein_g: float = 3.0

class CaseMetadata(BaseModel):
    category: Literal["A", "B", "C", "D", "E", "F", "G"]
    ground_truth: MacroGroundTruth
    expected_route: str
    tolerance: MacroTolerance = MacroTolerance()
    notes: str = ""
```

---

## Case Categories

| Category | Description | Typical tolerance (kcal) | Expected route |
|---|---|---|---|
| A | Explicit metric quantities (`100g Haferflocken`) | ±30 | `determine_agent` |
| B | Natural German portion language, no grams (`eine Handvoll Nüsse`) | ±80 | `determine_agent` |
| C | Restaurant / fast-food chain items | ±80 | `search_agent` |
| D | Restaurant occasion with vague context | ±100 | `search_agent` |
| E | Two-entry edit pairs (prior entry + correction) | varies | `determine_agent` |
| F | Mixed quantity detail level | ±60 | `determine_agent` or `search_agent` |
| G | Ambiguous entries requiring clarification | n/a | `clarify` |

---

## Case File Format

YAML files in `eval/data/cases_*.yaml`:

```yaml
cases:
  - name: "A_001"
    inputs:
      text: "100g Haferflocken"
      previous_text: null
    expected_output: null          # Usually null — the pipeline output is what's scored
    metadata:
      category: "A"
      expected_route: "determine_agent"
      ground_truth:
        kcal: 372
        carbs_g: 58.7
        fat_g: 7.0
        protein_g: 13.0
      tolerance:
        kcal: 30
        carbs_g: 5.0
        fat_g: 2.0
        protein_g: 2.0
      notes: "Raw oats, explicit gram weight, tight tolerance"
```

---

## Evaluators (`eval/evaluators.py`)

All evaluators are `@dataclass` subclasses of `Evaluator[FoodLogInput, FoodLogOutput, CaseMetadata]`.

### 1. `MacroAccuracyEvaluator`

Scores how close predicted macros are to ground truth. Applied at **dataset level** (all cases).

Scoring per macro:
```
err = |predicted - expected|
score = 1.0                              if err <= tolerance
      = max(0, 1 - (err - tol) / 2*tol) otherwise  # linear decay, reaches 0 at 3× tolerance
```

Returns a dict with individual and combined scores:
- `kcal_score`, `carbs_score`, `fat_score`, `protein_score` — 0.0–1.0 each
- `macro_accuracy` — unweighted mean of the four

### 2. `RoutingEvaluator`

Binary check: `route_used == expected_route`. Applied at **dataset level** (all cases).

Special case: category F accepts either `determine_agent` or `search_agent`.

Returns a single `EvaluationReason`.

### 3. `PortionInferenceEvaluator`

Scores `portion_assumptions` against German DGE reference portions using `LLMJudge`. Applied at **case level**, only for categories **A, B, E** (where the input lacks explicit weights).

- Model: `openrouter:google/gemini-2.0-flash-001`
- Rubric: German-language DGE criteria (realistic meal sizes, reference portions for meat/veg/sides)
- Returns `portion_inference` score: 1.0 plausible / 0.5 small deviations / 0.0 unrealistic
- Short-circuits to 1.0 if `portion_assumptions` is empty

---

## Dataset Assembly (`eval/datasets.py`)

```python
dataset = build_dataset()
```

`build_dataset()`:
1. Reads `cases_a.yaml` through `cases_f.yaml` in order
2. Validates each case against `FoodLogInput` and `CaseMetadata`
3. For categories A, B, E: attaches `PortionInferenceEvaluator()` at the case level
4. Returns `Dataset(evaluators=[MacroAccuracyEvaluator(), RoutingEvaluator()], ...)`

---

## Running Evals

```bash
uv run python -m eval.runner
```

The runner:
1. Calls `build_dataset()` to load all cases
2. Calls `dataset.evaluate(task, max_concurrency=4)`
3. Prints a summary table via `report.print()`
4. Prints per-category breakdown via `per_category_report(results)`
5. Saves flat JSON to `eval/results/latest.json`

The `task` function in `runner.py` wires to the pipeline:
```python
async def task(inp: FoodLogInput) -> FoodLogOutput:
    return await run_food_pipeline(inp)
```

Swap the `run_food_pipeline` import to point at the real pipeline.

### Output format (`eval/results/latest.json`)

```json
[
  {
    "name": "A_001",
    "category": "A",
    "macro_accuracy": 0.97,
    "kcal_score": 1.0,
    "carbs_score": 0.88,
    "fat_score": 1.0,
    "protein_score": 1.0,
    "RoutingEvaluator": 1.0,
    "portion_inference": 0.5
  }
]
```

---

## Running V2 Agent Evals

The v2 process-note agent suite is separate from the macro eval runner and uses
`pydantic-evals` with an LLM judge. It makes live model calls and requires
`OPENROUTER_API_KEY`.

Run all stages:

```bash
uv run python -m eval.agent_runner
```

Run one stage:

```bash
uv run python -m eval.agent_runner --stage food
```

Available stages:

| Stage | What it calls |
|---|---|
| `intake` | `run_intake_pipeline` |
| `food` | `run_food_pipeline` |
| `water` | `run_water_pipeline` |
| `workout` | `run_workout_pipeline` |
| `process_note_v2` | `run_process_note_pipeline` |

Cases live in `eval/data/agent_cases.yaml`. Each case documents the behavior it
is testing with `metadata.tests`, describes the desired result in
`metadata.expected_outcome`, and can define deterministic `required_fields`
checked before the judge scores semantics.

Results are written to:

```text
eval/results/agent_latest.json
```

---

## Case Generation (`eval/generate_cases.py`)

Generates cases from the NutriBench v2 dataset (English meal descriptions with macro ground truth).

```bash
python -m eval.generate_cases \
    --input eval/data/nutribench_raw.jsonl \
    --output eval/data/cases_pending.yaml \
    --model anthropic:claude-sonnet-4-6 \
    --seed 42
```

Flow:
1. Load NutriBench JSONL
2. Split into pools: "has explicit quantities" (→ categories A, E, F) vs "no quantities" (→ B, C, D, G)
3. Sample records and run parallel LLM calls via pydantic-ai `Agent`
4. LLM adapts each record to a German food log entry, returning `LLMAdaptResult` (structured output)
5. Assign sequential names (`A_001`, `B_042`, …)
6. If a category hits its target count, overflow cases are redirected to another category
7. Write to `cases_pending.yaml` — macro ground truths may still be `null` and need manual lookup

Use `python -m eval.models` (`validate_cases_yaml`) to check which pending cases still need macros filled in.

---

## Adding a New Evaluator

1. **Define the class** in `eval/evaluators.py`:

```python
@dataclass
class MyEvaluator(Evaluator[FoodLogInput, FoodLogOutput, CaseMetadata]):
    async def evaluate(
        self, ctx: EvaluatorContext[FoodLogInput, FoodLogOutput, CaseMetadata]
    ) -> dict[str, EvaluationReason | float] | EvaluationReason:
        # ctx.inputs   → FoodLogInput
        # ctx.output   → FoodLogOutput (pipeline result)
        # ctx.metadata → CaseMetadata (ground truth, tolerance, category)
        score = ...
        return EvaluationReason(value=score, reason="...")
```

2. **Attach it** in `eval/datasets.py`:
   - Dataset-level (all cases): add to the `evaluators=[...]` list in `build_dataset()`
   - Case-level (specific categories): add to `case_evaluators` inside the loop

3. **Verify**: run `uv run python -m eval.runner` and check the new score key appears in `latest.json`.
