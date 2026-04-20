"""Download NutriBench v2 from Hugging Face and write it as JSONL.

Usage:
    python -m eval.download_nutribench
    python -m eval.download_nutribench --split train --output eval/data/nutribench_raw.jsonl

Note:
    Authenticate first for gated/private access, for example:
    huggingface-cli login
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DATASET_NAME = "dongx1997/NutriBench"
DATASET_CONFIG = "v2"
DEFAULT_OUTPUT = Path("eval/data/nutribench_raw.jsonl")
REQUIRED_FIELDS = ("meal_description", "carb", "fat", "protein", "energy", "country")


def _pick_split(dataset: Any, requested_split: str | None) -> tuple[str, Any]:
    available_splits = list(dataset.keys())
    if not available_splits:
        raise ValueError("No splits found in dataset")

    if requested_split:
        if requested_split not in dataset:
            raise ValueError(
                f"Requested split '{requested_split}' not found. "
                f"Available splits: {', '.join(available_splits)}"
            )
        return requested_split, dataset[requested_split]

    if "train" in dataset:
        return "train", dataset["train"]

    first_split = sorted(available_splits)[0]
    return first_split, dataset[first_split]


def _normalize_row(row: dict[str, Any]) -> dict[str, Any]:
    # Keep a stable schema expected by eval tooling.
    normalized = {field: row.get(field) for field in REQUIRED_FIELDS}
    if normalized["country"] is None:
        normalized["country"] = "USA"
    return normalized


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download dongx1997/NutriBench (v2) and export JSONL"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output JSONL path",
    )
    parser.add_argument(
        "--split",
        default=None,
        help="Dataset split to export (defaults to train or first available)",
    )
    args = parser.parse_args()

    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency 'datasets'. Install it with: uv add datasets"
        ) from exc

    dataset = load_dataset(DATASET_NAME, DATASET_CONFIG)
    split_name, split_dataset = _pick_split(dataset, args.split)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with args.output.open("w", encoding="utf-8") as f:
        for row in split_dataset:
            record = _normalize_row(dict(row))
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1

    print(f"Wrote {count} records from split '{split_name}' to {args.output}")


if __name__ == "__main__":
    main()

