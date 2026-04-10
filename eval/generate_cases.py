"""Generate German food logging eval cases from NutriBench v2 samples.

Usage:
    python -m eval.generate_cases --input eval/data/nutribench_raw.jsonl \\
        --output eval/data/cases_pending.yaml --model anthropic:claude-sonnet-4-6 --seed 42

    # Dry run (5 cases, no file written):
    python -m eval.generate_cases ... --dry-run

    # Resume an interrupted run (skip sources already in output file):
    python -m eval.generate_cases ... --resume
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import random
import re
import sys
from collections import defaultdict
from io import StringIO
from pathlib import Path
from typing import Any

import anyio
from dotenv import load_dotenv
from pydantic import ValidationError
from ruamel.yaml import YAML

load_dotenv()

from eval.models import (
    AdaptedCase,
    AdaptedCaseMetadata,
    FoodLogInput,
    LLMAdaptResult,
    NullableMacroGroundTruth,
    NutribenchRecord,
)
from eval.prompts.adapt_prompts import SYSTEM_PROMPT, get_user_prompt

logger = logging.getLogger(__name__)

DEFAULT_TARGET_COUNTS: dict[str, int] = {
    "A": 40,
    "B": 40,
    "C": 30,
    "D": 30,
    "E": 20,
    "F": 30,
    "G": 10,
}

# Sample ~25% more than target to allow for discards
_BUFFER_FACTOR = 1.25
_MAX_CONCURRENT = 5
# Max re-prompts when a category is full before giving up on a record
_MAX_RETRIES = 3

# Pattern for detecting explicit quantity/unit references in meal descriptions
_QTY_PATTERN = re.compile(
    r"\b\d+(\.\d+)?\s*(g|ml|oz|cup|cups|tbsp|tsp|lb|kg|piece|pieces|slice|slices|serving|servings)\b",
    re.I,
)

# Categories whose records are drawn from the "has quantities" pool
_QTY_CATEGORIES = {"A", "E", "F"}
# Categories whose records are drawn from the "no quantities" pool
_NO_QTY_CATEGORIES = {"B", "C", "D", "G"}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_nutribench(path: Path) -> list[dict]:
    """Load and validate NutriBench v2 records from a JSONL file."""
    records: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
                record = NutribenchRecord.model_validate(raw)
                records.append(record.model_dump())
            except (json.JSONDecodeError, ValidationError) as exc:
                logger.warning("Line %d: skipping invalid record — %s", line_no, exc)
    return records


# ---------------------------------------------------------------------------
# Sampling
# ---------------------------------------------------------------------------


def sample_for_categories(
    records: list[dict],
    target_per_category: dict[str, int],
    seed: int,
) -> dict[str, list[dict]]:
    """Draw a buffered sample of records and group by target category pool.

    Records with explicit quantities (digits + unit words) are candidates for
    categories A, E, F.  Records without are candidates for B, C, D, G.
    Actual category assignment happens via the LLM; this function just organises
    the draw.

    Returns a dict mapping each category letter to a list of sampled records.
    Sampling is done with replacement when the pool is smaller than required
    (relevant only for small placeholder datasets).
    """
    rng = random.Random(seed)

    qty_pool = [r for r in records if _QTY_PATTERN.search(r["meal_description"])]
    no_qty_pool = [r for r in records if not _QTY_PATTERN.search(r["meal_description"])]

    # Graceful fallback when a pool is empty (e.g. all placeholder records have no units)
    if not qty_pool:
        qty_pool = records
    if not no_qty_pool:
        no_qty_pool = records

    result: dict[str, list[dict]] = {}

    for cat, pool in [
        *[(_c, qty_pool) for _c in _QTY_CATEGORIES],
        *[(_c, no_qty_pool) for _c in _NO_QTY_CATEGORIES],
    ]:
        n = math.ceil(target_per_category.get(cat, 0) * _BUFFER_FACTOR)
        if n <= len(pool):
            result[cat] = rng.sample(pool, n)
        else:
            result[cat] = rng.choices(pool, k=n)

    return result


# ---------------------------------------------------------------------------
# LLM adaptation
# ---------------------------------------------------------------------------


async def adapt_case(
    record: dict,
    category_hint: str,
    name: str,
    client: Any,
    redirect: bool = False,
) -> AdaptedCase:
    """Call the LLM to adapt one NutriBench record and return an AdaptedCase.

    `client` is a pydantic-ai Agent[None, LLMAdaptResult].
    `name` is a provisional placeholder — callers reassign it after all results
    are collected and sorted by LLM-assigned category.
    `redirect` signals that this is a retry after a full-category overflow; the
    prompt will tell the LLM it may deviate freely from the original record.
    """
    user_prompt = get_user_prompt(record, category_hint, redirect=redirect)
    result = await client.run(user_prompt)
    llm: LLMAdaptResult = result.output

    # Warn (but accept) if the LLM assigned G to a record with explicit quantities
    if llm.category == "G" and _QTY_PATTERN.search(record["meal_description"]):
        logger.warning(
            "%s: LLM assigned category G to a record with explicit quantities — accepted as discard",
            name,
        )

    return AdaptedCase(
        name=name,
        source=f"NutriBench v2 | original: '{record['meal_description']}'",
        inputs=FoodLogInput(
            text=llm.text,
            previous_text=llm.previous_text,
        ),
        expected_output=None,
        metadata=AdaptedCaseMetadata(
            category=llm.category,
            expected_route=llm.expected_route,
            ground_truth=NullableMacroGroundTruth(),
            tolerance=llm.tolerance,
            notes=llm.notes,
        ),
    )


# ---------------------------------------------------------------------------
# YAML I/O
# ---------------------------------------------------------------------------


def _make_yaml() -> YAML:
    y = YAML()
    y.default_flow_style = False
    y.width = 4096
    y.preserve_quotes = True
    return y


def _case_to_dict(case: AdaptedCase) -> dict:
    return {
        "name": case.name,
        "source": case.source,
        "inputs": {
            "text": case.inputs.text,
            "previous_text": case.inputs.previous_text,
        },
        "expected_output": None,
        "metadata": {
            "category": case.metadata.category,
            "expected_route": case.metadata.expected_route,
            "ground_truth": {
                "kcal": case.metadata.ground_truth.kcal,
                "carbs_g": case.metadata.ground_truth.carbs_g,
                "fat_g": case.metadata.ground_truth.fat_g,
                "protein_g": case.metadata.ground_truth.protein_g,
            },
            "tolerance": {
                "kcal": case.metadata.tolerance.kcal,
                "carbs_g": case.metadata.tolerance.carbs_g,
                "fat_g": case.metadata.tolerance.fat_g,
                "protein_g": case.metadata.tolerance.protein_g,
            },
            "notes": case.metadata.notes,
        },
    }


def _load_existing(output_path: Path) -> tuple[list[dict], set[str]]:
    """Return (raw case dicts from existing file, set of source strings)."""
    if not output_path.exists():
        return [], set()
    y = _make_yaml()
    with open(output_path, encoding="utf-8") as f:
        data = y.load(f) or {}
    cases: list[dict] = list(data.get("cases") or [])
    sources = {c["source"] for c in cases if "source" in c}
    return cases, sources


def _assign_names(
    new_cases: list[AdaptedCase],
    existing_count_per_cat: dict[str, int],
) -> list[AdaptedCase]:
    """Sort new cases by LLM-assigned category and assign sequential names."""
    by_cat: dict[str, list[AdaptedCase]] = defaultdict(list)
    for c in new_cases:
        by_cat[c.metadata.category].append(c)

    named: list[AdaptedCase] = []
    for cat in sorted(by_cat):
        offset = existing_count_per_cat.get(cat, 0)
        for i, c in enumerate(by_cat[cat], start=offset + 1):
            c.name = f"{cat}_{i:03d}"
            named.append(c)
    return named


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


async def run(
    input_path: Path,
    output_path: Path,
    target_counts: dict[str, int],
    model: str,
    seed: int,
    dry_run: bool = False,
    resume: bool = False,
) -> None:
    from pydantic_ai import Agent

    records = load_nutribench(input_path)
    print(f"Loaded {len(records)} NutriBench records from {input_path}")

    grouped = sample_for_categories(records, target_counts, seed)

    # Build flat task list: (record, category_hint)
    all_tasks: list[tuple[dict, str]] = [
        (record, cat_hint)
        for cat_hint in sorted(grouped)
        for record in grouped[cat_hint]
    ]

    if dry_run:
        all_tasks = all_tasks[:5]
        print(f"Dry run: processing {len(all_tasks)} cases (no file will be written)")

    # Resume: skip records whose source string already exists in the output file
    existing_raw, existing_sources = (
        _load_existing(output_path) if (resume and not dry_run) else ([], set())
    )

    tasks_to_process = [
        (r, c) for r, c in all_tasks
        if f"NutriBench v2 | original: '{r['meal_description']}'" not in existing_sources
    ]

    if resume and existing_raw:
        print(
            f"Resuming: {len(existing_raw)} existing case(s) kept, "
            f"{len(tasks_to_process)} new case(s) to process"
        )

    # Compute per-category index offsets from existing cases
    existing_count_per_cat: dict[str, int] = defaultdict(int)
    for c in existing_raw:
        cat = (c.get("metadata") or {}).get("category", "?")
        try:
            idx = int(c["name"].split("_")[1])
            existing_count_per_cat[cat] = max(existing_count_per_cat[cat], idx)
        except (IndexError, ValueError, KeyError):
            pass

    agent: Agent[None, LLMAdaptResult] = Agent(
        model,
        output_type=LLMAdaptResult,
        system_prompt=SYSTEM_PROMPT,
    )

    new_cases: list[AdaptedCase] = []
    errors: list[str] = []
    redirects: list[str] = []
    lock = anyio.Lock()
    semaphore = anyio.Semaphore(_MAX_CONCURRENT)

    # Per-category accepted counts, seeded from existing cases so caps account
    # for any cases already written in a previous (resumed) run.
    category_counts: dict[str, int] = {
        cat: existing_count_per_cat.get(cat, 0) for cat in target_counts
    }

    async def process_one(record: dict, cat_hint: str, idx: int) -> None:
        source_snippet = record["meal_description"][:50]
        current_hint = cat_hint
        is_redirect = False

        async with semaphore:
            for attempt in range(_MAX_RETRIES):
                try:
                    case = await adapt_case(
                        record, current_hint, f"_pending_{idx}", agent, redirect=is_redirect
                    )
                except Exception as exc:
                    logger.error(
                        "Case #%d (%s, %r) attempt %d: %s",
                        idx, current_hint, source_snippet, attempt + 1, exc,
                    )
                    async with lock:
                        errors.append(f"#{idx} {current_hint}: {exc}")
                    return

                async with lock:
                    assigned = case.metadata.category
                    cap = target_counts.get(assigned, 0)

                    if category_counts.get(assigned, 0) < cap:
                        # Category has room — accept
                        category_counts[assigned] = category_counts.get(assigned, 0) + 1
                        new_cases.append(case)
                        total_done = len(new_cases) + len(errors)
                        tag = f"REDIR×{attempt}" if attempt > 0 else "OK"
                        print(
                            f"  [{total_done:3d}/{len(tasks_to_process)}] "
                            f"[{tag}] hint={cat_hint} → cat={assigned} | "
                            f"{case.inputs.text[:60]}"
                        )
                        return

                    # Category is full — find the neediest unfull category
                    unfull = sorted(
                        [c for c in target_counts if category_counts.get(c, 0) < target_counts[c]],
                        key=lambda c: target_counts[c] - category_counts.get(c, 0),
                        reverse=True,
                    )

                    if not unfull:
                        # Every category is at or above target — accept as overshoot
                        new_cases.append(case)
                        total_done = len(new_cases) + len(errors)
                        print(
                            f"  [{total_done:3d}/{len(tasks_to_process)}] "
                            f"[OVER] hint={cat_hint} → cat={assigned} | "
                            f"{case.inputs.text[:60]}"
                        )
                        return

                    new_hint = unfull[0]
                    redirects.append(
                        f"#{idx}: {assigned} full (attempt {attempt + 1}/{_MAX_RETRIES}) "
                        f"→ retrying as {new_hint}"
                    )
                    print(
                        f"  [REDIR] #{idx} cat={assigned} full "
                        f"→ hint={new_hint} (attempt {attempt + 1}/{_MAX_RETRIES})"
                    )
                    current_hint = new_hint
                    is_redirect = True
                    # loop continues with new hint

            # Exhausted all retries without finding a category with room
            async with lock:
                errors.append(
                    f"#{idx} {cat_hint}: exhausted {_MAX_RETRIES} redirect attempts"
                )
            logger.warning(
                "Case #%d (%r): gave up after %d redirect attempts", idx, source_snippet, _MAX_RETRIES
            )

    print(
        f"\nProcessing {len(tasks_to_process)} case(s) "
        f"(max {_MAX_CONCURRENT} concurrent LLM calls)..."
    )
    async with anyio.create_task_group() as tg:
        for i, (record, cat_hint) in enumerate(tasks_to_process):
            tg.start_soon(process_one, record, cat_hint, i)

    # Assign final names based on LLM-assigned categories
    named_new = _assign_names(new_cases, existing_count_per_cat)

    if dry_run:
        print("\n=== Dry Run Output ===")
        y = _make_yaml()
        for c in named_new:
            stream = StringIO()
            y.dump({"case": _case_to_dict(c)}, stream)
            print(stream.getvalue())

    all_dicts = list(existing_raw) + [_case_to_dict(c) for c in named_new]
    y = _make_yaml()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        y.dump({"cases": all_dicts}, f)
    print(f"\nWrote {len(all_dicts)} case(s) to {output_path}")

    _print_summary(new_cases, target_counts, errors, redirects)


def _print_summary(
    new_cases: list[AdaptedCase],
    target_counts: dict[str, int],
    errors: list[str],
    redirects: list[str] | None = None,
) -> None:
    by_cat: dict[str, int] = defaultdict(int)
    for c in new_cases:
        by_cat[c.metadata.category] += 1

    print("\n=== Generation Summary ===")
    print(f"{'Category':<10} {'Generated':>10} {'Target':>10}")
    print("-" * 34)
    for cat in sorted("ABCDEFG"):
        gen = by_cat.get(cat, 0)
        tgt = target_counts.get(cat, 0)
        status = "OK" if gen >= tgt else "LOW"
        print(f"{cat:<10} {gen:>10} {tgt:>10}  {status}")
    print("-" * 34)
    total_gen = sum(by_cat.values())
    total_tgt = sum(target_counts.values())
    print(f"{'Total':<10} {total_gen:>10} {total_tgt:>10}")
    if redirects:
        print(f"\n  {len(redirects)} redirect(s):")
        for r in redirects:
            print(f"    - {r}")
    if errors:
        print(f"\n  {len(errors)} error(s):")
        for e in errors:
            print(f"    - {e}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Generate German food logging eval cases from NutriBench v2"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("eval/data/nutribench_raw.jsonl"),
        help="Path to NutriBench v2 JSONL input file",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("eval/data/cases_pending.yaml"),
        help="Path to output YAML file",
    )
    parser.add_argument(
        "--model",
        default="openrouter:anthropic/claude-sonnet-4-6",
        help="pydantic-ai model string (e.g. openrouter:anthropic/claude-sonnet-4-6)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed for sampling")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Process 5 cases, print results, and write them to the output file",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip cases whose source string already appears in the output file",
    )
    args = parser.parse_args()

    anyio.run(
        run,
        args.input,
        args.output,
        DEFAULT_TARGET_COUNTS,
        args.model,
        args.seed,
        args.dry_run,
        args.resume,
    )


if __name__ == "__main__":
    main()
