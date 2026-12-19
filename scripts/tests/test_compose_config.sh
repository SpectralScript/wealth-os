#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CLI="${ROOT_DIR}/scripts/wealth-os"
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
WEALTH_OS_COMPOSE_PROJECT_PREFIX=wealth-os
API_IMAGE=registry.internal/wealth-os-api:1.2.3
WEB_IMAGE=registry.internal/wealth-os-web:1.2.3
JWT_SECRET_KEY=0123456789abcdef0123456789abcdef
DATA_SOURCE_CREDENTIAL_SECRET=abcdef0123456789abcdef0123456789
CORS_ORIGINS=https://wealth-os.internal
POSTGRES_DB=wealth_os
POSTGRES_USER=wealth_os
POSTGRES_PASSWORD=strong-postgres-password
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
DATABASE_URL=postgresql+psycopg://wealth_os:strong-postgres-password@postgres:5432/wealth_os
REDIS_URL=redis://redis:6379/0
ARTIFACT_STORAGE_BACKEND=s3
ARTIFACT_LOCAL_ROOT=/var/lib/wealthquant/artifacts
ARTIFACT_S3_ENDPOINT_URL=http://minio:9000
ARTIFACT_S3_BUCKET=wealthquant-artifacts
ARTIFACT_S3_ACCESS_KEY=artifact-access
ARTIFACT_S3_SECRET_KEY=artifact-secret
TUSHARE_TOKEN=
TUSHARE_BASE_URL=https://api.tushare.pro
NEXT_PUBLIC_API_BASE_URL=https://api.wealth-os.internal
CADDY_EMAIL=ops@internal.test
CADDY_WEB_HOST=wealth-os.internal
CADDY_API_HOST=api.wealth-os.internal
BACKUP_ROOT=/backups/wealth-os
CLICKHOUSE_USER=wealth_os
CLICKHOUSE_PASSWORD=strong-clickhouse-password
CLICKHOUSE_DB=wealth_os
MINIO_ROOT_USER=wealthos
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

render_profile_config() {
  local environment="$1"
  local profile="$2"
  local output="$3"
  local env_file="${TMP_DIR}/.${environment}.env"
  "${CLI}" "${environment}" config \
    --env-file "${env_file}" \
    --profile "${profile}" >"${output}"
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

extract_service_block() {
  local file="$1"
  local service="$2"
  local output="$3"
  awk -v header="  ${service}:" '
    $0 == header {
      capture = 1
    }
    capture && $0 ~ /^  [A-Za-z0-9_-]+:$/ && $0 != header {
      exit
    }
    capture {
      print
    }
  ' "${file}" >"${output}"
}

assert_file_contains() {
  local relative_path="$1"
  local expected="$2"
  [[ -f "${ROOT_DIR}/${relative_path}" ]] || fail "缺少 ${relative_path}"
  assert_contains "${ROOT_DIR}/${relative_path}" "${expected}"
}

assert_file_absent() {
  local relative_path="$1"
  local unexpected="$2"
  [[ -f "${ROOT_DIR}/${relative_path}" ]] || fail "缺少 ${relative_path}"
  assert_absent "${ROOT_DIR}/${relative_path}" "${unexpected}"
}

assert_path_absent() {
  local relative_path="$1"
  [[ ! -e "${ROOT_DIR}/${relative_path}" ]] || fail "不应存在 ${relative_path}"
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
assert_absent "${ROOT_DIR}/infra/docker/api.Dockerfile" "AS sandbox-gateway"
assert_absent "${ROOT_DIR}/infra/docker/api.Dockerfile" "AS qlib-sandbox"
assert_absent "${ROOT_DIR}/infra/docker/api.Dockerfile" "AS ibkr-connector"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "--extra quant-sources-cn"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "--extra quant-optimization"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "--extra quant-qlib"
assert_absent "${ROOT_DIR}/infra/docker/api.Dockerfile" "--extra qlib-native"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "useradd --uid 10001"
assert_contains "${ROOT_DIR}/infra/docker/api.Dockerfile" "USER 10001:10001"
assert_absent "${ROOT_DIR}/infra/docker/api.Dockerfile" "USER 0:0"
assert_absent "${ROOT_DIR}/infra/docker/api.Dockerfile" "docker-cli"
assert_file_contains infra/docker/api.Dockerfile \
  "COPY . /app"
assert_file_contains .dockerignore "!.github/ci-policy.json"
[[ -f "${ROOT_DIR}/docs/project/data-platform-legacy-inventory.json" ]] ||
  fail "缺少当前数据平台负向门禁清单"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "AS development"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "AS test"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "AS production"
assert_contains "${ROOT_DIR}/infra/docker/web.Dockerfile" "USER node"

render_config development "${TMP_DIR}/development.yml"
render_config test "${TMP_DIR}/test.yml"
render_config staging "${TMP_DIR}/staging.yml"
render_config production "${TMP_DIR}/production.yml"
render_profile_config staging research-execution \
  "${TMP_DIR}/staging-research.yml"
render_profile_config production research-execution \
  "${TMP_DIR}/production-research.yml"
extract_service_block "${TMP_DIR}/development.yml" "api" "${TMP_DIR}/development-api.yml"
extract_service_block "${TMP_DIR}/development.yml" "web" "${TMP_DIR}/development-web.yml"
extract_service_block \
  "${TMP_DIR}/development.yml" \
  "research-worker" \
  "${TMP_DIR}/development-research-worker.yml"
extract_service_block \
  "${TMP_DIR}/development.yml" \
  "data-worker" \
  "${TMP_DIR}/development-data-worker.yml"
extract_service_block \
  "${TMP_DIR}/development.yml" \
  "data-scheduler" \
  "${TMP_DIR}/development-data-scheduler.yml"

assert_contains "${TMP_DIR}/development.yml" "target: development"
assert_contains "${TMP_DIR}/development.yml" "source: ${ROOT_DIR}/apps/api"
assert_contains "${TMP_DIR}/development.yml" "UV_PROJECT: /app/infra/quant-development"
assert_contains "${TMP_DIR}/development.yml" 'UV_NO_SYNC: "true"'
for config in pyproject.toml uv.lock; do
  assert_contains "${TMP_DIR}/development.yml" "source: ${ROOT_DIR}/infra/quant-development/$config"
  assert_contains "${TMP_DIR}/development.yml" "target: /app/infra/quant-development/$config"
  assert_absent "${TMP_DIR}/production.yml" "target: /app/infra/quant-development/$config"
done
assert_contains "${TMP_DIR}/development.yml" "api_source_venv:"
assert_contains "${TMP_DIR}/development.yml" "additional_contexts:"
assert_contains "${TMP_DIR}/development.yml" "target: /wealth-quant"
grep -Eq '^[[:space:]]+- --reload$' "${TMP_DIR}/development-api.yml" ||
  fail "development API 必须开启热重载"
assert_contains "${TMP_DIR}/development-api.yml" "- --reload-dir"
assert_contains "${TMP_DIR}/development-api.yml" "- /app/apps/api/app"
assert_contains "${TMP_DIR}/development-api.yml" "- /wealth-quant/src"
assert_contains "${TMP_DIR}/development-api.yml" "source: ${ROOT_DIR}/apps/api"
assert_contains "${TMP_DIR}/development-web.yml" "- --turbopack"
assert_contains "${TMP_DIR}/development-web.yml" "source: ${ROOT_DIR}/apps/web"
assert_absent "${TMP_DIR}/production.yml" "target: /wealth-quant"
assert_absent "${TMP_DIR}/production.yml" "UV_PROJECT: /app/infra/quant-development"
extract_service_block "${TMP_DIR}/development.yml" "signal-worker" "${TMP_DIR}/signals.yml"
assert_contains "${TMP_DIR}/signals.yml" "--queues=research.signals"
assert_contains "${TMP_DIR}/signals.yml" "--hostname=signals@"
assert_contains "${TMP_DIR}/signals.yml" "target: /app/apps/api"
assert_absent "${TMP_DIR}/signals.yml" "BROKER_CREDENTIAL_MASTER_KEYS"
assert_absent "${TMP_DIR}/development-research-worker.yml" "research.signals"
for stage in staging production; do
  assert_absent "${TMP_DIR}/${stage}.yml" "signal-worker:"
  assert_contains "${TMP_DIR}/${stage}-research.yml" "--queues=research.signals"
done
assert_contains "${TMP_DIR}/development.yml" "research-worker:"
assert_contains "${TMP_DIR}/development.yml" "research-scheduler:"
assert_contains "${TMP_DIR}/development.yml" "data-worker:"
assert_contains "${TMP_DIR}/development.yml" "data-scheduler:"
assert_absent "${TMP_DIR}/development.yml" "broker-worker:"
assert_absent "${TMP_DIR}/development.yml" "broker-scheduler:"
assert_absent "${TMP_DIR}/development.yml" "ibkr-connector:"
assert_contains "${TMP_DIR}/development.yml" "CELERY_RESEARCH_QUEUE: research"
assert_contains "${TMP_DIR}/development.yml" "CELERY_DATA_QUEUE: data"
assert_absent "${TMP_DIR}/development.yml" "CELERY_BROKER_QUEUE"
assert_absent "${TMP_DIR}/development.yml" "BROKER_"
assert_absent "${TMP_DIR}/development.yml" "RESEARCH_SANDBOX_"
assert_contains "${TMP_DIR}/development.yml" "UV_CACHE_DIR: /tmp/uv-cache"
assert_contains "${TMP_DIR}/development.yml" "schedule=/tmp/celerybeat-schedule"
assert_contains "${TMP_DIR}/development.yml" "schedule=/tmp/data-celerybeat-schedule"
assert_contains "${TMP_DIR}/development.yml" "user: 10001:10001"
assert_contains "${TMP_DIR}/development.yml" "artifact_data:"
assert_contains "${TMP_DIR}/development.yml" "artifact-init:"
assert_contains "${ROOT_DIR}/compose.yml" "chown -R 10001:10001"
assert_contains \
  "${ROOT_DIR}/compose.yml" \
  "- artifact_data:/var/lib/wealthquant/artifacts"
assert_absent \
  "${ROOT_DIR}/compose.yml" \
  "- artifact_data:/var/lib/wealthquant/artifacts:ro"
assert_contains "${TMP_DIR}/development.yml" "wealth_quant_runtime_data:"
assert_contains \
  "${ROOT_DIR}/compose.yml" \
  "- wealth_quant_runtime_data:/var/lib/wealthquant/runtime"
assert_contains \
  "${TMP_DIR}/development-api.yml" \
  "WEALTH_QUANT_RUNTIME_ROOT: /var/lib/wealthquant/runtime"
assert_contains \
  "${TMP_DIR}/development-research-worker.yml" \
  "WEALTH_QUANT_RUNTIME_ROOT: /var/lib/wealthquant/runtime"
assert_absent "${TMP_DIR}/staging-research.yml" "qlib-sandbox-image:"
assert_absent "${TMP_DIR}/staging-research.yml" "SANDBOX_QLIB_CONTAINER_IMAGE:"
assert_absent \
  "${TMP_DIR}/development-research-worker.yml" \
  "BROKER_CREDENTIAL_MASTER_KEYS"
assert_absent "${TMP_DIR}/development-data-worker.yml" "JWT_SECRET_KEY"
assert_absent \
  "${TMP_DIR}/development-data-worker.yml" \
  "BROKER_CREDENTIAL_MASTER_KEYS"
assert_absent \
  "${TMP_DIR}/development-data-worker.yml" \
  "RESEARCH_SANDBOX_GATEWAY_TOKEN"
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'STRATEGY_HEALTH_ALERT_ENABLED: "false"'
assert_contains \
  "${TMP_DIR}/development-api.yml" \
  'STRATEGY_HEALTH_ALERT_ENABLED: "false"'
assert_absent \
  "${TMP_DIR}/development-data-scheduler.yml" \
  "STRATEGY_HEALTH_ALERT_WEBHOOK_SECRET"
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  "FX_AUTO_SYNC_LOOKBACK_DAYS: \"45\""
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  "TRADING_STATUS_AUTO_SYNC_LOOKBACK_DAYS: \"7\""
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'TUSHARE_TOKEN: ""'
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'DOCUMENT_ARCHIVE_ENABLED: "false"'
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'DOCUMENT_EXTRACTION_TIMEOUT_SECONDS: "20"'
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'DOCUMENT_EXTRACTION_MAX_PAGES: "300"'
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'DOCUMENT_EXTRACTION_MAX_CHARS: "1000000"'
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  'DOCUMENT_EXTRACTION_MAX_ATTEMPTS: "2"'
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  "ARTIFACT_STORAGE_BACKEND: s3"
assert_contains \
  "${TMP_DIR}/development-data-worker.yml" \
  "ARTIFACT_S3_SECRET_KEY: artifact-secret"
assert_contains \
  "${TMP_DIR}/development-data-scheduler.yml" \
  'DOCUMENT_ARCHIVE_ENABLED: "false"'
assert_absent \
  "${TMP_DIR}/development-data-scheduler.yml" \
  "DOCUMENT_EXTRACTION_"
assert_absent \
  "${TMP_DIR}/development-data-scheduler.yml" \
  "ARTIFACT_S3_SECRET_KEY"
assert_contains \
  "${TMP_DIR}/development-data-scheduler.yml" \
  "FX_AUTO_SYNC_ENABLED: \"true\""
assert_contains \
  "${TMP_DIR}/development-data-scheduler.yml" \
  "TRADING_STATUS_AUTO_SYNC_ENABLED: \"true\""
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
assert_absent "${TMP_DIR}/staging.yml" "target: sandbox-gateway"
assert_absent "${TMP_DIR}/staging-research.yml" "sandbox-gateway:"
assert_absent "${TMP_DIR}/production-research.yml" "sandbox-gateway:"
assert_absent "${TMP_DIR}/production-research.yml" "target: sandbox-gateway"
assert_absent "${TMP_DIR}/production.yml" "RESEARCH_SANDBOX_"
assert_absent "${TMP_DIR}/production.yml" "BROKER_"
assert_absent "${TMP_DIR}/production.yml" "CELERY_BROKER_QUEUE"
assert_absent "${TMP_DIR}/production.yml" "broker-worker:"
assert_absent "${TMP_DIR}/production.yml" "broker-scheduler:"
assert_absent "${TMP_DIR}/production.yml" "ibkr-connector:"
assert_contains "${TMP_DIR}/production.yml" "data-worker:"
assert_contains "${TMP_DIR}/production.yml" "data-scheduler:"
assert_contains "${TMP_DIR}/production.yml" "CELERY_DATA_QUEUE: data"
assert_contains "${TMP_DIR}/production.yml" "FX_AUTO_SYNC_ENABLED: \"true\""
assert_contains "${TMP_DIR}/production.yml" "TRADING_STATUS_AUTO_SYNC_ENABLED: \"true\""
assert_contains "${TMP_DIR}/production.yml" "STRATEGY_HEALTH_ALERT_ENABLED: \"false\""
assert_contains "${TMP_DIR}/production.yml" "schedule=/tmp/data-celerybeat-schedule"
assert_contains "${TMP_DIR}/production.yml" "user: 10001:10001"
assert_contains "${TMP_DIR}/production.yml" "user: 1000:1000"
assert_contains "${TMP_DIR}/production.yml" "read_only: true"
assert_contains "${TMP_DIR}/production.yml" "UV_CACHE_DIR: /tmp/uv-cache"
assert_contains "${TMP_DIR}/production.yml" "/app/apps/web/.next/cache"
assert_absent "${TMP_DIR}/production.yml" "research-worker:"
assert_absent "${TMP_DIR}/production.yml" "research-scheduler:"
assert_path_absent apps/api/app/api/sandbox_gateway.py
assert_file_absent compose.deploy.yml "/var/run/docker.sock:/var/run/docker.sock"
assert_file_contains compose.staging.yml 'profiles: ["research-execution"]'
assert_file_contains compose.production.yml 'profiles: ["research-execution"]'

assert_file_contains Makefile "./scripts/wealth-os development up"
assert_file_contains Makefile "./scripts/wealth-os test verify"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-os-ci policy"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-os-ci api"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-os-ci web"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-os-ci full"
assert_file_absent .github/workflows/ci.yml "./scripts/wealth-os-ci s3"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-os-ci backup"
assert_file_absent .github/workflows/ci.yml "continue-on-error"
assert_file_contains .github/workflows/deploy-production.yml \
  "./scripts/wealth-os staging deploy"
assert_file_contains .github/workflows/deploy-production.yml \
  "./scripts/wealth-os production deploy"
assert_file_contains .github/workflows/deploy-production.yml \
  "WEALTH_OS_STAGING_ENV"
assert_file_contains .github/workflows/deploy-production.yml \
  "WEALTH_OS_PRODUCTION_ENV"
assert_file_contains .github/workflows/deploy-production.yml \
  "WEALTH_QUANT_PRODUCTION_ENV"
assert_file_contains .github/workflows/deploy-production.yml \
  "needs: deploy-staging"
assert_file_contains .github/workflows/deploy-production.yml \
  "STAGING_CANDIDATE_SHA256"
assert_file_contains scripts/ops/deploy_local.sh \
  'exec "${ROOT_DIR}/scripts/wealth-os" production deploy'
assert_file_contains .dockerignore "apps/api/.venv"
assert_files_absent_regex 'compose\.dev\.yml|compose\.prod\.yml' \
  "${ROOT_DIR}/README.md" \
  "${ROOT_DIR}/docs/operations" \
  "${ROOT_DIR}/docs/project" \
  "${ROOT_DIR}/.github/workflows"

echo "Compose 配置测试通过"
