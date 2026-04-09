"""
Run evals against the live agent pipeline.

Usage:
    uv run python evals/run.py                      # all suites
    uv run python evals/run.py --suite food         # food only (fastest)
    uv run python evals/run.py --suite workout
    uv run python evals/run.py --suite water
    uv run python evals/run.py --concurrency 1      # serial (cheaper on tokens)

Requires OPENROUTER_API_KEY, SUPABASE_URL, and SUPABASE_API_KEY in .env (or environment).
"""

import argparse
import asyncio

from dotenv import load_dotenv

load_dotenv()

# Imports that need env vars must come after load_dotenv()
from calories.service import process_note  # noqa: E402
from evals.datasets import food_dataset, water_dataset, workout_dataset  # noqa: E402


async def main(suite: str | None, concurrency: int) -> None:
    suites = {
        "food": food_dataset,
        "workout": workout_dataset,
        "water": water_dataset,
    }
    to_run = {suite: suites[suite]} if suite else suites

    for name, dataset in to_run.items():
        print(f"\n{'=' * 60}")
        print(f"Suite: {name}  ({len(dataset.cases)} cases)")
        print("=" * 60)
        report = await dataset.evaluate(
            process_note,
            max_concurrency=concurrency,
        )
        report.print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run pydantic-evals against the linden agent pipeline.")
    parser.add_argument(
        "--suite",
        choices=["food", "workout", "water"],
        default=None,
        help="Which eval suite to run (default: all)",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Max concurrent LLM calls (default: 5)",
    )
    args = parser.parse_args()
    asyncio.run(main(args.suite, args.concurrency))
