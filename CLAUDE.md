# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

A FastAPI server managed with `uv`.

## Commands

```bash
# Install dependencies
uv sync

# Run the development server
uv run uvicorn main:app --reload

# Add a dependency
uv add <package>
```

The server runs at `http://127.0.0.1:8000`. Interactive API docs are available at `/docs`.

## Architecture

- `main.py` — single-file FastAPI app; all routes live here for now
- `test_main.http` — HTTP scratch file for manual endpoint testing (JetBrains/VS Code REST client)
- Dependencies and Python version are declared in `pyproject.toml`; `uv.lock` pins exact versions