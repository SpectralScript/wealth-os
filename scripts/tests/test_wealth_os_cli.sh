#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CLI="${ROOT_DIR}/scripts/wealth-os"
LEGACY_CLI="${ROOT_DIR}/scripts/wealth-quant"
TMP_DIR="$(mktemp -d)"
FAKE_BIN="${TMP_DIR}/bin"
DOCKER_LOG="${TMP_DIR}/docker.log"
LAST_OUTPUT=""
LAST_STATUS=0
FAKE_DOCKER_FAIL_PATTERN=""
FAKE_POSTGRES_CONTAINER=""

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

mkdir -p "${FAKE_BIN}"

cat >"${FAKE_BIN}/docker" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"${FAKE_DOCKER_LOG}"
if [[ -n "${FAKE_DOCKER_FAIL_PATTERN:-}" && "$*" == *"${FAKE_DOCKER_FAIL_PATTERN}"* ]]; then
  exit 42
fi
if [[ -n "${FAKE_POSTGRES_CONTAINER:-}" && "$*" == *"ps -q postgres"* ]]; then
  printf '%s\n' "${FAKE_POSTGRES_CONTAINER}"
fi
if [[ -n "${FAKE_POSTGRES_CONTAINER:-}" && "$*" == inspect\ --format* ]]; then
  if [[ "$*" == *"com.docker.compose.project"* ]]; then
    printf '%s\n' "${FAKE_COMPOSE_PROJECT:-wealth-os-development}"
  elif [[ "$*" == *"com.docker.compose.service"* ]]; then
    printf '%s\n' "${FAKE_COMPOSE_SERVICE:-postgres}"
  fi
fi
EOF
chmod +x "${FAKE_BIN}/docker"

fail() {
  echo "测试失败：$*" >&2
  exit 1
}

run_cli() {
  : >"${DOCKER_LOG}"
  set +e
  LAST_OUTPUT="$({
    PATH="${FAKE_BIN}:${PATH}" \
      FAKE_DOCKER_LOG="${DOCKER_LOG}" \
      FAKE_DOCKER_FAIL_PATTERN="${FAKE_DOCKER_FAIL_PATTERN}" \
      FAKE_POSTGRES_CONTAINER="${FAKE_POSTGRES_CONTAINER}" \
      FAKE_COMPOSE_PROJECT="${FAKE_COMPOSE_PROJECT:-}" \
      FAKE_COMPOSE_SERVICE="${FAKE_COMPOSE_SERVICE:-}" \
      DRY_RUN="${FAKE_DRY_RUN:-1}" \
      BACKUP_ROOT="${TMP_DIR}/backups" \
      "${CLI}" "$@"
  } 2>&1)"
  LAST_STATUS=$?
  set -e
}

assert_success() {
  [[ "${LAST_STATUS}" -eq 0 ]] || fail "命令应成功，实际状态为 ${LAST_STATUS}，输出：${LAST_OUTPUT}"
}

assert_failure_contains() {
  local expected="$1"
  [[ "${LAST_STATUS}" -ne 0 ]] || fail "命令应失败，实际成功"
  [[ "${LAST_OUTPUT}" == *"${expected}"* ]] ||
    fail "失败输出未包含“${expected}”：${LAST_OUTPUT}"
}

assert_log_contains() {
  local expected="$1"
  grep -F -- "${expected}" "${DOCKER_LOG}" >/dev/null ||
    fail "Docker 调用未包含“${expected}”：$(cat "${DOCKER_LOG}")"
}

assert_log_order() {
  local first="$1"
  local second="$2"
  local first_line
  local second_line
  first_line="$(grep -nF -- "${first}" "${DOCKER_LOG}" | head -1 | cut -d: -f1 || true)"
  second_line="$(grep -nF -- "${second}" "${DOCKER_LOG}" | head -1 | cut -d: -f1 || true)"
  [[ -n "${first_line}" && -n "${second_line}" && "${first_line}" -lt "${second_line}" ]] ||
    fail "Docker 调用顺序不正确：“${first}”应早于“${second}”：$(cat "${DOCKER_LOG}")"
}

assert_log_before_regex() {
  local first="$1"
  local second_regex="$2"
  local first_line
  local second_line
  first_line="$(grep -nF -- "${first}" "${DOCKER_LOG}" | head -1 | cut -d: -f1 || true)"
  second_line="$(grep -nE -- "${second_regex}" "${DOCKER_LOG}" | head -1 | cut -d: -f1 || true)"
  [[ -n "${first_line}" && -n "${second_line}" && "${first_line}" -lt "${second_line}" ]] ||
    fail "Docker 调用顺序不正确：“${first}”应早于匹配“${second_regex}”的调用：$(cat "${DOCKER_LOG}")"
}

assert_log_empty() {
  [[ ! -s "${DOCKER_LOG}" ]] || fail "参数校验失败时不应调用 Docker：$(cat "${DOCKER_LOG}")"
}

assert_log_absent() {
  local unexpected="$1"
  if grep -F -- "${unexpected}" "${DOCKER_LOG}" >/dev/null; then
    fail "Docker 调用不应包含“${unexpected}”：$(cat "${DOCKER_LOG}")"
  fi
}

run_cli dev ps --env-file .env.development.example
assert_success
assert_log_contains "compose --project-name wealth-os-development"
assert_log_contains "--env-file ${ROOT_DIR}/.env.development.example"
assert_log_contains "-f ${ROOT_DIR}/compose.yml -f ${ROOT_DIR}/compose.development.yml"
assert_log_contains "ps"

: >"${DOCKER_LOG}"
set +e
LAST_OUTPUT="$({
  PATH="${FAKE_BIN}:${PATH}" \
    FAKE_DOCKER_LOG="${DOCKER_LOG}" \
    WEALTH_OS_COMPOSE_PROJECT_PREFIX= \
    "${LEGACY_CLI}" dev ps --env-file .env.development.example
} 2>&1)"
LAST_STATUS=$?
set -e
assert_success
[[ "${LAST_OUTPUT}" == *"scripts/wealth-quant 已弃用"* ]] ||
  fail "兼容入口未输出迁移提示：${LAST_OUTPUT}"
assert_log_contains "compose --project-name wealth-os-development"

run_cli development ps --env-file .env.development.example --profile monitoring
assert_success
assert_log_contains "--profile monitoring"

run_cli development up --env-file .env.development.example
assert_success
assert_log_order "up -d --wait postgres redis" "run --rm api uv run alembic upgrade head"
assert_log_before_regex "run --rm api uv run alembic upgrade head" ' up -d --wait$'

run_cli development up api --env-file .env.development.example
assert_success
assert_log_contains "up -d --wait api"

run_cli development reset-database --env-file .env.development.example
assert_failure_contains "必须提供 --confirm-development-database-reset"
assert_log_empty

run_cli test reset-database --env-file .env.test.example \
  --confirm-development-database-reset
assert_failure_contains "reset-database 仅允许 development 环境"
assert_log_empty

FAKE_POSTGRES_CONTAINER="development-postgres-container"
run_cli development reset-database --env-file .env.development.example \
  --confirm-development-database-reset
assert_success
assert_log_order "stop api data-worker data-scheduler research-worker signal-worker research-scheduler" \
  "up -d --wait postgres"
assert_log_order "up -d --wait postgres" "ps -q postgres"
assert_log_contains "inspect --format {{ index .Config.Labels \"com.docker.compose.project\" }} development-postgres-container"
assert_log_contains "inspect --format {{ index .Config.Labels \"com.docker.compose.service\" }} development-postgres-container"
assert_log_contains "WHERE datname = 'wealth_os' AND pid <> pg_backend_pid();"
assert_log_order "dropdb --if-exists --force -U wealth_os wealth_os" \
  "createdb -U wealth_os -O wealth_os wealth_os"
assert_log_order "createdb -U wealth_os -O wealth_os wealth_os" \
  "run --rm api uv run alembic upgrade head"
assert_log_order "run --rm api uv run alembic upgrade head" \
  "run --rm api uv run alembic current --check-heads"
[[ "${LAST_OUTPUT}" == *"project=wealth-os-development service=postgres database=wealth_os"* ]] ||
  fail "归零命令未输出精确目标：${LAST_OUTPUT}"
FAKE_POSTGRES_CONTAINER=""

run_cli development health --env-file .env.development.example
assert_success
assert_log_contains "app.workers.data_celery_app:data_celery_app inspect ping"
assert_log_contains 'destination="data@$(hostname)"'
assert_log_absent "app.workers.broker_celery_app:broker_celery_app inspect ping"

run_cli prod down
assert_failure_contains "production 环境执行 down 必须提供 --confirm-production"

run_cli production down --confirm-production
assert_success
assert_log_contains "--project-name wealth-os-production"
assert_log_contains "down"

run_cli unknown ps
assert_failure_contains "不支持的运行环境"

run_cli test run invalid
assert_failure_contains "test run 仅支持 api、web 或 all"
assert_log_empty

run_cli staging config
assert_failure_contains "staging 环境必须提供真实环境文件"

cat >"${TMP_DIR}/weak.env" <<'EOF'
APP_ENV=production
APP_VERSION=1.2.3
API_IMAGE=wealth-os-api:1.2.3
WEB_IMAGE=wealth-os-web:1.2.3
JWT_SECRET_KEY=replace-with-at-least-32-random-bytes
POSTGRES_PASSWORD=replace-with-strong-postgres-password
DATABASE_URL=postgresql+psycopg://wealth_os:replace-with-strong-postgres-password@postgres:5432/wealth_os
CADDY_EMAIL=admin@example.com
CADDY_WEB_HOST=wealth-os.example.com
CADDY_API_HOST=api.wealth-os.example.com
EOF
run_cli production config --env-file "${TMP_DIR}/weak.env"
assert_failure_contains "JWT_SECRET_KEY 不能使用示例值"

FAKE_DOCKER_FAIL_PATTERN=""
run_cli test run all
assert_success
assert_log_order "build api-test web-test" "up -d --wait postgres redis"
assert_log_order "up -d --wait postgres redis" "run --rm api-test"
assert_log_order "run --rm api-test" "run --rm web-test"
assert_log_order "run --rm web-test" "down --volumes --remove-orphans"

FAKE_DOCKER_FAIL_PATTERN="run --rm api-test"
run_cli test run api
assert_failure_contains ""
assert_log_contains "down --volumes --remove-orphans"
FAKE_DOCKER_FAIL_PATTERN=""

cat >"${TMP_DIR}/production.env" <<'EOF'
APP_ENV=production
APP_VERSION=1.2.3
API_IMAGE=registry.internal/wealth-os-api:1.2.3
WEB_IMAGE=registry.internal/wealth-os-web:1.2.3
JWT_SECRET_KEY=0123456789abcdef0123456789abcdef
DATA_SOURCE_CREDENTIAL_SECRET=abcdef0123456789abcdef0123456789
CORS_ORIGINS=https://wealth-os.internal
POSTGRES_DB=wealth_os
POSTGRES_USER=wealth_os
POSTGRES_PASSWORD=strong-postgres-password
DATABASE_URL=postgresql+psycopg://wealth_os:strong-postgres-password@postgres:5432/wealth_os
REDIS_URL=redis://redis:6379/0
ARTIFACT_STORAGE_BACKEND=s3
ARTIFACT_S3_ENDPOINT_URL=http://minio:9000
ARTIFACT_S3_BUCKET=wealthquant-artifacts
ARTIFACT_S3_ACCESS_KEY=artifact-access
ARTIFACT_S3_SECRET_KEY=artifact-secret
NEXT_PUBLIC_API_BASE_URL=https://api.wealth-os.internal
CADDY_EMAIL=ops@internal.test
CADDY_WEB_HOST=wealth-os.internal
CADDY_API_HOST=api.wealth-os.internal
EOF

run_cli development inventory --env-file .env.development.example
assert_failure_contains "inventory 仅支持 staging 或 production 环境"
assert_log_empty

run_cli production inventory --env-file "${TMP_DIR}/production.env"
assert_success
assert_log_contains "run --rm --no-deps api /app/apps/api/.venv/bin/python -m app.cli.wealth_quant_migration_inventory preflight --json"

run_cli production inventory --env-file "${TMP_DIR}/production.env" \
  collect --scope all --confirm-read-only --exact-counts --observe-seconds 30
assert_success
assert_log_contains "app.cli.wealth_quant_migration_inventory collect --scope all --confirm-read-only --exact-counts --observe-seconds 30"

cp "${TMP_DIR}/production.env" "${TMP_DIR}/missing-alert.env"
printf '\nSTRATEGY_HEALTH_ALERT_ENABLED=true\n' >>"${TMP_DIR}/missing-alert.env"
run_cli production config --env-file "${TMP_DIR}/missing-alert.env"
assert_failure_contains "启用策略健康外部告警时 webhook 必须使用 HTTPS"

FAKE_DRY_RUN=0
run_cli production deploy --env-file "${TMP_DIR}/production.env"
assert_failure_contains "G01"
assert_log_empty

run_cli production release-check --env-file "${TMP_DIR}/production.env"
assert_failure_contains "发布清单 SHA-256"
assert_log_empty

run_cli production release-check --verify-image --env-file "${TMP_DIR}/production.env"
assert_failure_contains "发布清单 SHA-256"
assert_log_empty

run_cli development ps --verify-image
assert_failure_contains "--verify-image 仅适用于 release-check"
assert_log_empty

for command in up migrate; do
  run_cli production "${command}" --env-file "${TMP_DIR}/production.env"
  assert_failure_contains "通过 deploy 执行"
  assert_log_empty
done

run_cli staging deploy --env-file "${TMP_DIR}/production.env" --local-build
assert_failure_contains "APP_ENV 必须为 staging"

sed 's/APP_ENV=production/APP_ENV=staging/' "${TMP_DIR}/production.env" >"${TMP_DIR}/staging.env"
run_cli staging deploy --env-file "${TMP_DIR}/staging.env" --local-build
assert_failure_contains "已审定的镜像 digest"
assert_log_empty

mkdir "${TMP_DIR}/incomplete-release"
{
  printf 'WEALTH_QUANT_RELEASE_BUNDLE=%s\n' "${TMP_DIR}/incomplete-release"
  printf 'WEALTH_QUANT_RELEASE_VERSION=0.2.0\n'
  printf 'WEALTH_QUANT_RELEASE_WHEEL_SHA256=%064d\n' 0
  printf 'WEALTH_QUANT_RELEASE_MANIFEST_SHA256=%064d\n' 0
} >>"${TMP_DIR}/staging.env"
run_cli staging deploy --env-file "${TMP_DIR}/staging.env"
assert_failure_contains "发布包核验阻断"
assert_log_empty

FAKE_DRY_RUN=1
run_cli staging deploy --env-file "${TMP_DIR}/staging.env"
assert_failure_contains "deploy 需要正式备份"
assert_log_empty

sed '$d' "${CLI}" >"${TMP_DIR}/deploy-functions.sh"
run_release_check_flow() {
  bash -s "${TMP_DIR}/deploy-functions.sh" "$1" <<'EOF'
source "$1"
ENVIRONMENT=staging
COMMAND=release-check
preflight_deploy() { echo preflight; }
read_env_value() {
  case "$1" in
    API_IMAGE) echo ghcr.io/spectral-script/wealth-os-api@sha256:abcdef ;;
    WEALTH_QUANT_RELEASE_VERSION) echo 0.2.0 ;;
    WEALTH_QUANT_RELEASE_WHEEL_SHA256) printf '%064d\n' 0 ;;
  esac
}
docker() {
  [[ "$*" == 'run --rm --pull never --network none --read-only --tmpfs /tmp --entrypoint '* ]] ||
    return 1
  echo runtime
  [[ "${scenario}" != mismatch ]]
}
scenario="$2"
if [[ "${scenario}" != static ]]; then
  parse_options --verify-image
fi
dispatch_command
EOF
}

[[ "$(run_release_check_flow static)" == preflight ]] ||
  fail "静态发布预检启动了镜像"
[[ "$(run_release_check_flow approved)" == $'preflight\nruntime' ]] ||
  fail "镜像核验必须在发布预检后，以禁网、只读、禁止拉取的方式运行"
if run_release_check_flow mismatch >/dev/null; then
  fail "镜像运行时不兼容时应返回失败"
fi

run_deploy_flow() {
  bash -s "${TMP_DIR}/deploy-functions.sh" "$1" <<'EOF'
# 仅桩替换外部制品、Docker 和数据库，保留实际编排顺序与停写门禁。
source "$1"
ENVIRONMENT=staging
COMPOSE_COMMAND=(fake_compose)
preflight_deploy() { echo preflight; }
prepare_images() { echo pull; }
verify_release_runtime() { echo runtime; [[ "${scenario}" != mismatch ]]; }
backup_existing_database() { echo backup; }
start_dependencies() { echo dependencies; }
start_application() { echo start; }
run_healthcheck() { echo health; }
print_deploy_summary() { echo summary; }
fake_compose() {
  case "$*" in
    *'ps --status paused --services')
      if [[ "${scenario}" == paused ]]; then echo research-worker; fi ;;
    *'alembic upgrade head') echo upgrade ;;
    *'alembic current --check-heads') echo schema; [[ "${scenario}" != incompatible ]] ;;
  esac
}
scenario="$2"
deploy_environment
EOF
}

flow=$(run_deploy_flow approved)
[[ "${flow}" == $'preflight\npull\nruntime\nbackup\ndependencies\nupgrade\nschema\nstart\nhealth\nsummary' ]] ||
  fail "部署编排没有先验证身份并在核对 Schema 后启动应用"
for scenario in mismatch paused incompatible; do
  if flow=$(run_deploy_flow "${scenario}" 2>&1); then
    fail "${scenario} 应阻断部署"
  fi
  [[ "${flow}" != *$'\nstart' ]] || fail "${scenario} 继续启动了应用"
  if [[ "${scenario}" != incompatible ]]; then
    [[ "${flow}" != *$'\nbackup' ]] || fail "${scenario} 继续执行了备份"
  fi
done

run_health_fixture() {
  bash -s "${TMP_DIR}/deploy-functions.sh" "$1" <<'EOF'
source "$1"
ENVIRONMENT=staging
COMPOSE_COMMAND=(fake_compose)
read_env_value() { echo 1.2.3; }
fake_compose() {
  if [[ "$*" == "exec -T api "* ]]; then
    python3 - "$6" "$7" "$8" "${health_status}" <<'PY'
import io
import json
import sys
from unittest.mock import patch

source, environment, version, status = sys.argv[1:]
sys.argv = ["-c", environment, version]
payload = {"status": status, "environment": environment, "version": version}
with patch("urllib.request.urlopen", return_value=io.StringIO(json.dumps(payload))):
    exec(source)
PY
  fi
}
health_status="$2"
run_healthcheck
EOF
}

run_health_fixture OK
if flow=$(run_health_fixture DEGRADED 2>&1); then
  fail "HTTP 200 的 DEGRADED 应阻断发布晋升"
fi
[[ "${flow}" == *"健康状态、环境或版本不符合准入条件"* ]] || fail "未执行严格发布健康校验"

echo "CLI 测试通过"
