# --- Builder Stage ---
FROM python:3.11-slim AS builder

# Install uv inside the builder
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /uvx /bin/

WORKDIR /app

# Enable bytecode compilation and disable cache for optimal docker builds
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

# Install project dependencies into a virtual environment
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev --no-extra eval

# Copy application code and finalize sync
COPY . /app
RUN uv sync --frozen --no-dev --no-extra eval


# --- Final Stage ---
FROM python:3.11-slim

# Install system dependencies (curl for healthchecks)
RUN apt-get update \
	&& apt-get install -y --no-install-recommends curl \
	&& rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy the prepared virtual environment and project files from builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app /app

# Set Python path and virtual environment activation
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH=/app

# Expose the API port
EXPOSE 8000

# Start FastAPI from the current project layout
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
