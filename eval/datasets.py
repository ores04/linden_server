from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml
from pydantic import ValidationError

from pydantic_evals import Case, Dataset

from eval.evaluators import MacroAccuracyEvaluator, RoutingEvaluator
from eval.models import CaseMetadata, FoodLogInput, FoodLogOutput

_DATA_DIR = Path(__file__).parent / "data"
_CATEGORY_FILES = ["cases_a", "cases_b", "cases_c", "cases_d", "cases_e", "cases_f"]

# Categories where portion inference is relevant (no explicit weight in input)
_PORTION_INFERENCE_CATEGORIES = {"A", "B", "E"}


def _load_raw_cases() -> list[dict]:
    raw_cases: list[dict] = []
    for stem in _CATEGORY_FILES:
        path = _DATA_DIR / f"{stem}.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data is None:
            continue
        if isinstance(data, dict):
            cases = data.get("cases") or []
        elif isinstance(data, list):
            # Support legacy files that use a top-level YAML list.
            cases = data
        else:
            raise ValueError(f"Unsupported YAML shape in {path.name}: {type(data).__name__}")

        if not isinstance(cases, list):
            raise ValueError(f"Invalid 'cases' format in {path.name}: expected a list")

        raw_cases.extend(cases)
    return raw_cases


def build_dataset(
    categories: list[str] | None = None,
) -> Dataset[FoodLogInput, FoodLogOutput, CaseMetadata]:
    cases: list[Case[FoodLogInput, FoodLogOutput, CaseMetadata]] = []
    for i, raw_case in enumerate(_load_raw_cases()):
        name = raw_case.get("name") or f"case_{i}"
        try:
            inputs = FoodLogInput.model_validate(raw_case["inputs"])
        except (ValidationError, KeyError) as exc:
            raise ValueError(f"Case {name!r}: invalid inputs — {exc}") from exc

        try:
            metadata = CaseMetadata.model_validate(raw_case["metadata"])
        except (ValidationError, KeyError) as exc:
            raise ValueError(f"Case {name!r}: invalid metadata — {exc}") from exc

        expected_output: FoodLogOutput | None = None
        if raw_case.get("expected_output") is not None:
            try:
                expected_output = FoodLogOutput.model_validate(raw_case["expected_output"])
            except ValidationError as exc:
                raise ValueError(f"Case {name!r}: invalid expected_output — {exc}") from exc

        if categories and metadata.category not in categories:
            continue

        # PortionInferenceEvaluator disabled — uncomment to re-enable
        # case_evaluators: tuple = ()
        # if metadata.category in _PORTION_INFERENCE_CATEGORIES:
        #     case_evaluators = (PortionInferenceEvaluator(),)
        case_evaluators: tuple = ()

        cases.append(
            Case(
                name=name,
                inputs=inputs,
                metadata=metadata,
                expected_output=expected_output,
                evaluators=case_evaluators,
            )
        )

    return Dataset(
        name="german_food_logging",
        cases=cases,
        evaluators=[MacroAccuracyEvaluator(), RoutingEvaluator()],
    )


def per_category_report(results: list[dict]) -> None:
    """Group eval results by category and print mean scores."""
    by_category: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        cat = r.get("category", "unknown")
        by_category[cat].append(r)

    print("\n=== Per-category breakdown ===")
    for cat in sorted(by_category):
        group = by_category[cat]
        score_keys = [k for k in group[0] if k not in ("name", "category") and isinstance(group[0][k], (int, float))]
        print(f"\nCategory {cat} ({len(group)} cases):")
        for key in score_keys:
            values = [r[key] for r in group if isinstance(r.get(key), (int, float))]
            if values:
                mean = sum(values) / len(values)
                print(f"  {key}: {mean:.3f}")
