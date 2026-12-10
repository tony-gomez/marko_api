#!/usr/bin/env bash
# Runs ON the server, started by the deploy workflow:
#   API_IMAGE=ghcr.io/owner/repo:<sha> GHCR_USER=<user> ./deploy.sh < registry-token
# Pulls the image and restarts the stack; exits non-zero if it does not become healthy.
set -euo pipefail

: "${API_IMAGE:?API_IMAGE is required}"
: "${GHCR_USER:?GHCR_USER is required}"
export API_IMAGE

cd "$(dirname "$0")"
compose=(docker compose -f compose.prod.yaml)

docker login ghcr.io --username "$GHCR_USER" --password-stdin
trap 'docker logout ghcr.io >/dev/null' EXIT

"${compose[@]}" pull --quiet api
# --wait blocks until every container reports healthy, and fails if one does not.
"${compose[@]}" up --detach --wait --wait-timeout 120 --remove-orphans
"${compose[@]}" ps

docker image prune --force >/dev/null
