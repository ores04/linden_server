.PHONY: eval dev install generate generate-dry validate

install:
	uv sync

dev:
	uv run uvicorn main:app --reload

eval:
	uv run python -m eval.runner

generate:
	uv run python -m eval.generate_cases \
		--input eval/data/nutribench_raw.jsonl \
		--output eval/data/cases_pending.yaml \
		--model openrouter:google/gemini-3.1-pro-preview \
		--seed 42

generate-dry:
	uv run python -m eval.generate_cases \
		--input eval/data/nutribench_raw.jsonl \
		--output eval/data/cases_pending.yaml \
		--model openrouter:anthropic/claude-sonnet-4-6 \
		--seed 42 \
		--dry-run

validate:
	uv run python -c "from eval.models import validate_cases_yaml; validate_cases_yaml('eval/data/cases_pending.yaml')"
