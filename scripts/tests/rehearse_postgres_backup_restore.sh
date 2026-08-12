#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_SCRIPT="${ROOT_DIR}/scripts/ops/backup_postgres.sh"
RESTORE_SCRIPT="${ROOT_DIR}/scripts/ops/restore_postgres.sh"
MANIFEST_TOOL="${ROOT_DIR}/scripts/ops/postgres_backup_manifest.py"
ENV_FILE="${WEALTH_OS_REHEARSAL_ENV_FILE:-${ROOT_DIR}/.env.test.example}"
COMPOSE_PROJECT="${WEALTH_OS_REHEARSAL_PROJECT:-wealth-os-t05-backup-rehearsal}"
BACKUP_ROOT="${BACKUP_ROOT:?必须为隔离演练显式设置 BACKUP_ROOT}"
POSTGRES_USER="${POSTGRES_USER:-wealth_quant_test}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-wealth_quant_test}"
RUN_SUFFIX="${RUN_SUFFIX:-$(date -u +%Y%m%dT%H%M%S)}"
SOURCE_DB="wealth_os_t05_source_${RUN_SUFFIX}"
TARGET_A="wealth_os_t05_restore_a_${RUN_SUFFIX}"
TARGET_B="wealth_os_t05_restore_b_${RUN_SUFFIX}"
EXISTING_TARGET="wealth_os_t05_existing_${RUN_SUFFIX}"
POSTGRES_CONTAINER=""
BACKUP_FILE="${BACKUP_ROOT}/postgres/${SOURCE_DB}-${RUN_SUFFIX}.dump"
MANIFEST="${BACKUP_FILE}.manifest.json"
RECEIPT_A="${BACKUP_ROOT}/postgres/${TARGET_A}.receipt.json"
RECEIPT_B="${BACKUP_ROOT}/postgres/${TARGET_B}.receipt.json"
REPORT="${BACKUP_ROOT}/postgres/rehearsal-${RUN_SUFFIX}.json"

fail() {
  echo "错误：$*" >&2
  exit 1
}

validate_identifier() {
  local name="$1"
  local value="$2"
  [[ "${value}" =~ ^[A-Za-z_][A-Za-z0-9_]{0,62}$ ]] ||
    fail "${name} 不是安全 PostgreSQL identifier：${value}"
}

compose() {
  docker compose --env-file "${ENV_FILE}" --project-name "${COMPOSE_PROJECT}" \
    -f "${ROOT_DIR}/compose.yml" -f "${ROOT_DIR}/compose.test.yml" "$@"
}

psql_value() {
  local database="$1"
  local query="$2"
  docker exec "${POSTGRES_CONTAINER}" psql -X -A -t -v ON_ERROR_STOP=1 \
    -U "${POSTGRES_USER}" -d "${database}" -c "${query}"
}

cleanup() {
  local status=$?
  if [[ -n "${POSTGRES_CONTAINER}" ]]; then
    for database in "${TARGET_A}" "${TARGET_B}" "${EXISTING_TARGET}" "${SOURCE_DB}"; do
      if [[ "${database}" =~ ^wealth_os_t05_[A-Za-z0-9_]{1,48}$ ]]; then
        docker exec "${POSTGRES_CONTAINER}" dropdb --if-exists \
          -U "${POSTGRES_USER}" "${database}" >/dev/null 2>&1 || true
      fi
    done
  fi
  if [[ "${KEEP_REHEARSAL_ENV:-0}" != "1" ]]; then
    compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  fi
  return "${status}"
}
trap cleanup EXIT

for value in "${SOURCE_DB}" "${TARGET_A}" "${TARGET_B}" "${EXISTING_TARGET}"; do
  validate_identifier database "${value}"
done
[[ "${COMPOSE_PROJECT}" =~ ^wealth-os-t05-[a-z0-9-]+$ ]] ||
  fail "WEALTH_OS_REHEARSAL_PROJECT 必须使用 wealth-os-t05- 前缀"
[[ -f "${ENV_FILE}" && ! -L "${ENV_FILE}" ]] || fail "演练 env 文件不存在或为符号链接：${ENV_FILE}"
[[ -d "${BACKUP_ROOT}" && ! -L "${BACKUP_ROOT}" ]] || fail "BACKUP_ROOT 必须是已存在的非符号链接目录"
[[ ! -e "${REPORT}" && ! -L "${REPORT}" ]] || fail "拒绝覆盖已有演练报告：${REPORT}"

echo "[1/6] 启动隔离 PostgreSQL/Redis 并构建迁移镜像"
compose build api-test
compose up -d --wait postgres redis
POSTGRES_CONTAINER="$(compose ps -q postgres)"
[[ -n "${POSTGRES_CONTAINER}" ]] || fail "无法解析隔离 PostgreSQL 容器"

echo "[2/6] 创建源数据库、升级 migration head 并写入合成数据"
docker exec "${POSTGRES_CONTAINER}" createdb --template=template0 \
  -U "${POSTGRES_USER}" "${SOURCE_DB}"
SOURCE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${SOURCE_DB}"
compose run --rm --no-deps -e "DATABASE_URL=${SOURCE_URL}" api-test \
  uv run alembic upgrade head
psql_value "${SOURCE_DB}" "CREATE TABLE public.wealth_os_backup_rehearsal_fact (fact_id integer PRIMARY KEY, label text NOT NULL, amount numeric(18,4) NOT NULL); INSERT INTO public.wealth_os_backup_rehearsal_fact VALUES (1, 'alpha', 10.5000), (2, 'beta', -2.2500), (3, 'gamma', 99.0000);" >/dev/null
SOURCE_REVISION="$(psql_value "${SOURCE_DB}" "SELECT version_num FROM public.alembic_version")"
SOURCE_COUNT="$(psql_value "${SOURCE_DB}" "SELECT count(*) FROM public.wealth_os_backup_rehearsal_fact")"
SOURCE_HASH="$(psql_value "${SOURCE_DB}" "SELECT md5(string_agg(fact_id::text || ':' || label || ':' || amount::text, '|' ORDER BY fact_id)) FROM public.wealth_os_backup_rehearsal_fact")"

echo "[3/6] 生成 custom dump 与不可变 manifest"
BACKUP_ROOT="${BACKUP_ROOT}" \
POSTGRES_CONTAINER="${POSTGRES_CONTAINER}" \
POSTGRES_DB="${SOURCE_DB}" \
POSTGRES_USER="${POSTGRES_USER}" \
TIMESTAMP="${RUN_SUFFIX}Z" \
CREATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
BACKUP_FILE="${BACKUP_FILE}" \
BACKUP_MANIFEST="${MANIFEST}" \
BACKUP_RETENTION_CLASS=migration-baseline \
  bash "${BACKUP_SCRIPT}"
python3 "${MANIFEST_TOOL}" verify --manifest "${MANIFEST}" >/dev/null

echo "[4/6] 验证损坏备份、错误目标与非空目标均 fail-closed"
CORRUPT_FILE="${BACKUP_ROOT}/postgres/${SOURCE_DB}-${RUN_SUFFIX}.corrupt.dump"
cp "${BACKUP_FILE}" "${CORRUPT_FILE}"
printf 'corrupt\n' >>"${CORRUPT_FILE}"
if BACKUP_MANIFEST="${MANIFEST}" BACKUP_FILE="${CORRUPT_FILE}" \
  POSTGRES_CONTAINER="${POSTGRES_CONTAINER}" POSTGRES_DB="wealth_os_t05_corrupt_${RUN_SUFFIX}" \
  POSTGRES_USER="${POSTGRES_USER}" CONFIRM_RESTORE="restore:wealth_os_t05_corrupt_${RUN_SUFFIX}" \
  RESTORE_RECEIPT="${BACKUP_ROOT}/postgres/corrupt.receipt.json" bash "${RESTORE_SCRIPT}"; then
  fail "损坏备份不应恢复成功"
fi
if BACKUP_MANIFEST="${MANIFEST}" POSTGRES_CONTAINER="${POSTGRES_CONTAINER}" \
  POSTGRES_DB="${SOURCE_DB}" POSTGRES_USER="${POSTGRES_USER}" \
  CONFIRM_RESTORE="restore:${SOURCE_DB}" RESTORE_RECEIPT="${BACKUP_ROOT}/postgres/source.receipt.json" \
  bash "${RESTORE_SCRIPT}"; then
  fail "源数据库不应作为恢复目标"
fi
docker exec "${POSTGRES_CONTAINER}" createdb --template=template0 \
  -U "${POSTGRES_USER}" "${EXISTING_TARGET}"
if BACKUP_MANIFEST="${MANIFEST}" POSTGRES_CONTAINER="${POSTGRES_CONTAINER}" \
  POSTGRES_DB="${EXISTING_TARGET}" POSTGRES_USER="${POSTGRES_USER}" \
  CONFIRM_RESTORE="restore:${EXISTING_TARGET}" RESTORE_RECEIPT="${BACKUP_ROOT}/postgres/existing.receipt.json" \
  bash "${RESTORE_SCRIPT}"; then
  fail "已存在目标不应被覆盖"
fi

echo "[5/6] 从同一备份连续恢复两个隔离目标"
for target in "${TARGET_A}" "${TARGET_B}"; do
  receipt="${RECEIPT_A}"
  [[ "${target}" == "${TARGET_B}" ]] && receipt="${RECEIPT_B}"
  BACKUP_MANIFEST="${MANIFEST}" POSTGRES_CONTAINER="${POSTGRES_CONTAINER}" \
  POSTGRES_DB="${target}" POSTGRES_USER="${POSTGRES_USER}" \
  CONFIRM_RESTORE="restore:${target}" RESTORE_RECEIPT="${receipt}" \
  COMPLETED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)" bash "${RESTORE_SCRIPT}"
  TARGET_REVISION="$(psql_value "${target}" "SELECT version_num FROM public.alembic_version")"
  TARGET_COUNT="$(psql_value "${target}" "SELECT count(*) FROM public.wealth_os_backup_rehearsal_fact")"
  TARGET_HASH="$(psql_value "${target}" "SELECT md5(string_agg(fact_id::text || ':' || label || ':' || amount::text, '|' ORDER BY fact_id)) FROM public.wealth_os_backup_rehearsal_fact")"
  [[ "${TARGET_REVISION}" == "${SOURCE_REVISION}" ]] || fail "${target} migration revision 不一致"
  [[ "${TARGET_COUNT}" == "${SOURCE_COUNT}" ]] || fail "${target} 合成数据行数不一致"
  [[ "${TARGET_HASH}" == "${SOURCE_HASH}" ]] || fail "${target} 合成数据 hash 不一致"
done

echo "[6/6] 写入可机读演练报告"
MANIFEST_SHA256="$(python3 "${MANIFEST_TOOL}" checksum "${MANIFEST}")"
BACKUP_SHA256="$(python3 "${MANIFEST_TOOL}" checksum "${BACKUP_FILE}")"
umask 077
set -o noclobber
printf '{\n  "schema_version": 1,\n  "policy_id": "ci-policy-v1",\n  "status": "verified",\n  "source_revision": "%s",\n  "synthetic_row_count": %s,\n  "synthetic_row_hash": "%s",\n  "backup_sha256": "%s",\n  "manifest_sha256": "%s",\n  "repeat_restore_count": 2\n}\n' \
  "${SOURCE_REVISION}" "${SOURCE_COUNT}" "${SOURCE_HASH}" "${BACKUP_SHA256}" "${MANIFEST_SHA256}" >"${REPORT}"
chmod 600 "${REPORT}"
echo "PostgreSQL 备份恢复隔离演练通过：${REPORT}"
