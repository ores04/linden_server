#!/usr/bin/env bash
set -euo pipefail

# Build the Docker image via docker compose and push it to DigitalOcean Container Registry.
# Defaults can be overridden with env vars:
#   DOCR_REGISTRY=effortless-backend
#   DOCR_REPOSITORY=main-sever
#   DOCKER_SERVICE=api
#   LOCAL_IMAGE=linden-server:local
#   DOCKER_PLATFORM=linux/amd64
#   BUILD_METHOD=compose   # compose | buildx
#   BUILDX_BUILDER=do-builder
#   IMAGE_TAG=<tag>
#   DOCR_LOGIN_EXPIRY=1200

DOCR_REGISTRY="${DOCR_REGISTRY:-effortless-backend}"
DOCR_REPOSITORY="${DOCR_REPOSITORY:-main-sever}"
DOCKER_SERVICE="${DOCKER_SERVICE:-api}"
LOCAL_IMAGE="${LOCAL_IMAGE:-linden-server:local}"
DOCKER_PLATFORM="${DOCKER_PLATFORM:-linux/amd64}"
BUILD_METHOD="${BUILD_METHOD:-compose}"
BUILDX_BUILDER="${BUILDX_BUILDER:-do-builder}"
DOCR_LOGIN_EXPIRY="${DOCR_LOGIN_EXPIRY:-1200}"

if [[ -z "${IMAGE_TAG:-}" ]]; then
  IMAGE_TAG="$(git rev-parse --short HEAD)"
fi

IMAGE_BASE="registry.digitalocean.com/${DOCR_REGISTRY}/${DOCR_REPOSITORY}"

if ! command -v doctl >/dev/null 2>&1; then
  echo "Error: doctl is not installed or not in PATH." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: docker is not installed or not in PATH." >&2
  exit 1
fi

echo "Logging in to DigitalOcean Container Registry..."
doctl registry login --expiry-seconds "${DOCR_LOGIN_EXPIRY}"

if [[ "${BUILD_METHOD}" == "buildx" ]]; then
  echo "Building and pushing via buildx for ${DOCKER_PLATFORM}..."
  docker buildx create --use --name "${BUILDX_BUILDER}" >/dev/null 2>&1 || docker buildx use "${BUILDX_BUILDER}"
  docker buildx build \
    --platform "${DOCKER_PLATFORM}" \
    -t "${IMAGE_BASE}:${IMAGE_TAG}" \
    -t "${IMAGE_BASE}:latest" \
    --push \
    .

  echo "Done. Pushed ${IMAGE_BASE}:${IMAGE_TAG} and ${IMAGE_BASE}:latest"
  exit 0
fi

if [[ "${BUILD_METHOD}" != "compose" ]]; then
  echo "Error: BUILD_METHOD must be 'compose' or 'buildx'. Got '${BUILD_METHOD}'." >&2
  exit 1
fi

echo "Building service '${DOCKER_SERVICE}' via docker compose for ${DOCKER_PLATFORM}..."
DOCKER_DEFAULT_PLATFORM="${DOCKER_PLATFORM}" docker compose build "${DOCKER_SERVICE}"


echo "Tagging ${LOCAL_IMAGE} as ${IMAGE_BASE}:${IMAGE_TAG} and :latest"
docker tag "${LOCAL_IMAGE}" "${IMAGE_BASE}:${IMAGE_TAG}"
docker tag "${LOCAL_IMAGE}" "${IMAGE_BASE}:latest"

echo "Pushing ${IMAGE_BASE}:${IMAGE_TAG}"
docker push "${IMAGE_BASE}:${IMAGE_TAG}"

echo "Pushing ${IMAGE_BASE}:latest"
docker push "${IMAGE_BASE}:latest"

echo "Done. Pushed ${IMAGE_BASE}:${IMAGE_TAG} and ${IMAGE_BASE}:latest"

