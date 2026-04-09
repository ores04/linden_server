from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml
from pydantic import ValidationError

from pydantic_evals import Case, Dataset

from eval.evaluators import MacroAccuracyEvaluator, PortionInferenceEvaluator, RoutingEvaluator
from eval.models import CaseMetadata, FoodLogInput, FoodLogOutput

_CASES_PATH = Path(__file__).parent / "data" / "cases.yaml"

# Categories where portion inference is relevant (no explicit weight in input)
_PORTION_INFERENCE_CATEGORIES = {"A", "B", "E"}


def build_dataset() -> Dataset[FoodLogInput, FoodLogOutput, CaseMetadata]:
    raw = yaml.safe_load(_CASES_PATH.read_text(encoding="utf-8"))

    cases: list[Case[FoodLogInput, FoodLogOutput, CaseMetadata]] = []
    for i, raw_case in enumerate(raw["cases"]):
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

        # Attach PortionInferenceEvaluator at case level for relevant categories
        case_evaluators: tuple = ()
        if metadata.category in _PORTION_INFERENCE_CATEGORIES:
            case_evaluators = (PortionInferenceEvaluator(),)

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
