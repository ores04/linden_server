#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.env"

if [[ -f "${ENV_FILE}" ]]; then
  if grep -qE '^DISABLE_AUTH=true' "${ENV_FILE}"; then
    echo "Error: DISABLE_AUTH=true is set in .env — refusing to build/push with auth disabled." >&2
    exit 1
  fi
else
  echo "Warning: .env not found, skipping DISABLE_AUTH check." >&2
fi

cd "${SCRIPT_DIR}"
BUILD_METHOD=buildx DOCKER_PLATFORM=linux/amd64 ./push_docr.sh
