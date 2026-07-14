#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CLI="${ROOT_DIR}/scripts/wealth-quant"
TMP_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

fail() {
  echo "测试失败：$*" >&2
  exit 1
}

write_env_file() {
  local environment="$1"
  local path="$2"
  cat >"${path}" <<EOF
APP_ENV=${environment}
APP_VERSION=1.2.3
API_IMAGE=registry.internal/wealth-quant-api:1.2.3
WEB_IMAGE=registry.internal/wealth-quant-web:1.2.3
JWT_SECRET_KEY=0123456789abcdef0123456789abcdef
CORS_ORIGINS=https://quant.internal
POSTGRES_DB=wealth_quant
POSTGRES_USER=wealth_quant
POSTGRES_PASSWORD=strong-postgres-password
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
DATABASE_URL=postgresql+psycopg://wealth_quant:strong-postgres-password@postgres:5432/wealth_quant
REDIS_URL=redis://redis:6379/0
BROKER_LIVE_TRADING_ENABLED=false
TUSHARE_TOKEN=
TUSHARE_BASE_URL=https://api.tushare.pro
NEXT_PUBLIC_API_BASE_URL=https://api.quant.internal
CADDY_EMAIL=ops@internal.test
CADDY_WEB_HOST=quant.internal
CADDY_API_HOST=api.quant.internal
BACKUP_ROOT=/backups/wealth-quant
CLICKHOUSE_USER=wealth_quant
CLICKHOUSE_PASSWORD=strong-clickhouse-password
CLICKHOUSE_DB=wealth_quant
MINIO_ROOT_USER=wealthquant
MINIO_ROOT_PASSWORD=strong-minio-password
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=strong-grafana-password
EOF
  chmod 600 "${path}"
}

render_config() {
  local environment="$1"
  local output="$2"
  local env_file="${TMP_DIR}/.${environment}.env"
  write_env_file "${environment}" "${env_file}"
  "${CLI}" "${environment}" config --env-file "${env_file}" >"${output}"
}

assert_contains() {
  local file="$1"
  local expected="$2"
  grep -F -- "${expected}" "${file}" >/dev/null ||
    fail "${file} 未包含“${expected}”"
}

assert_absent() {
  local file="$1"
  local unexpected="$2"
  if grep -F -- "${unexpected}" "${file}" >/dev/null; then
    fail "${file} 不应包含“${unexpected}”"
  fi
}

assert_file_contains() {
  local relative_path="$1"
  local expected="$2"
  [[ -f "${ROOT_DIR}/${relative_path}" ]] || fail "缺少 ${relative_path}"
  assert_contains "${ROOT_DIR}/${relative_path}" "${expected}"
}

assert_files_absent_regex() {
  local regex="$1"
  shift
  local matches
  matches="$(grep -R -nE --include='*.md' --include='*.yml' --include='*.yaml' \
    "${regex}" "$@" 2>/dev/null || true)"
  [[ -z "${matches}" ]] || fail "仍存在旧运行入口：${matches}"
}

for file in \
  compose.yml \
  compose.development.yml \
  compose.test.yml \
  compose.deploy.yml \
  compose.staging.yml \
  compose.production.yml; do
  [[ -f "${ROOT_DIR}/${file}" ]] || fail "缺少 ${file}"
done

assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "AS development"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "AS test"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "AS production"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "AS development"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "AS test"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "AS production"

render_config development "${TMP_DIR}/development.yml"
render_config test "${TMP_DIR}/test.yml"
render_config staging "${TMP_DIR}/staging.yml"
render_config production "${TMP_DIR}/production.yml"

assert_contains "${TMP_DIR}/development.yml" "target: development"
assert_contains "${TMP_DIR}/development.yml" "source: ${ROOT_DIR}/apps/api"
assert_contains "${TMP_DIR}/development.yml" 'published: "8000"'
assert_contains "${TMP_DIR}/development.yml" 'published: "3000"'
assert_contains "${TMP_DIR}/test.yml" "api-test:"
assert_contains "${TMP_DIR}/test.yml" "web-test:"
assert_absent "${TMP_DIR}/test.yml" 'published: "8000"'
assert_absent "${TMP_DIR}/test.yml" 'published: "3000"'
assert_contains "${TMP_DIR}/staging.yml" "caddy:"
assert_contains "${TMP_DIR}/production.yml" "caddy:"
assert_contains "${TMP_DIR}/staging.yml" "APP_ENV: staging"
assert_contains "${TMP_DIR}/production.yml" "APP_ENV: production"
assert_contains "${TMP_DIR}/production.yml" 'BROKER_LIVE_TRADING_ENABLED: "false"'

assert_file_contains Makefile "./scripts/wealth-quant development up"
assert_file_contains Makefile "./scripts/wealth-quant test verify"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-quant test verify"
assert_file_contains .github/workflows/deploy-production.yml \
  "./scripts/wealth-quant production deploy"
assert_file_contains scripts/ops/deploy_local.sh \
  'exec "${ROOT_DIR}/scripts/wealth-quant" production deploy'
assert_file_contains .dockerignore "apps/api/.venv"
assert_files_absent_regex 'compose\.dev\.yml|compose\.prod\.yml' \
  "${ROOT_DIR}/README.md" \
  "${ROOT_DIR}/docs/operations" \
  "${ROOT_DIR}/docs/planning/handoff.md" \
  "${ROOT_DIR}/.github/workflows"

echo "Compose 配置测试通过"
