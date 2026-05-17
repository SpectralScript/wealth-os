#!/usr/bin/env bash
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env.production}"
API_HEALTH_URL="${API_HEALTH_URL:-http://localhost:8000/health}"
WEB_HEALTH_URL="${WEB_HEALTH_URL:-http://localhost:3000}"

print_step() {
	printf '+'
	printf ' %s' "$@"
	printf '\n'
}

run_step() {
	print_step "$@"
	if [[ "${DRY_RUN:-0}" != "1" ]]; then
		"$@"
	fi
}

run_env_step() {
	print_step "$@"
	if [[ "${DRY_RUN:-0}" != "1" ]]; then
		env "$@"
	fi
}

current_sha="$(git rev-parse --short HEAD)"
echo "deploy git sha: ${current_sha}"

run_env_step DRY_RUN="${DRY_RUN:-0}" bash scripts/ops/backup_postgres.sh
run_step docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" pull
run_step docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" up -d
run_step docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" exec -T api uv run alembic upgrade head
run_env_step API_HEALTH_URL="${API_HEALTH_URL}" WEB_HEALTH_URL="${WEB_HEALTH_URL}" bash scripts/ops/healthcheck.sh
