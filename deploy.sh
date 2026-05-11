#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.env"

if [[ -f "${ENV_FILE}" ]]; then
  if grep -qiE '^[[:space:]]*DISABLE_AUTH[[:space:]]*=[[:space:]]*(1|true|yes|on)([[:space:]]*(#.*)?)?$' "${ENV_FILE}"; then
    echo "Error: DISABLE_AUTH is enabled in .env — refusing to build/push with auth disabled." >&2
    exit 1
  fi
else
  echo "Warning: .env not found, skipping DISABLE_AUTH check." >&2
fi

cd "${SCRIPT_DIR}"
BUILD_METHOD=buildx DOCKER_PLATFORM=linux/amd64 ./push_docr.sh
