.PHONY: eval dev install

install:
	uv sync

dev:
	uv run uvicorn main:app --reload

eval:
	uv run python -m eval.runner
