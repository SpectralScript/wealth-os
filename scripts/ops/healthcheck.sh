#!/usr/bin/env bash
set -euo pipefail

API_HEALTH_URL="${API_HEALTH_URL:-http://localhost:8000/health}"
WEB_HEALTH_URL="${WEB_HEALTH_URL:-http://localhost:3000}"

check_url() {
	local label="$1"
	local url="$2"

	curl --fail --silent --show-error --max-time 10 "${url}" >/dev/null
	echo "${label} health OK"
}

check_url "API" "${API_HEALTH_URL}"
check_url "Web" "${WEB_HEALTH_URL}"
