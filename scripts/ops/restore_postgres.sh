#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST_TOOL="${SCRIPT_DIR}/postgres_backup_manifest.py"
BACKUP_ROOT="${BACKUP_ROOT:-/backups/wealth-os}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-wealth-os-development-postgres-1}"
POSTGRES_DB="${POSTGRES_DB:-wealth_os_restore}"
POSTGRES_USER="${POSTGRES_USER:-wealth_os}"
BACKUP_MANIFEST="${BACKUP_MANIFEST:-${BACKUP_ROOT}/postgres/example.dump.manifest.json}"
BACKUP_FILE="${BACKUP_FILE:-}"
PROTECTED_DATABASES="${PROTECTED_DATABASES:-postgres,template0,template1}"
COMPLETED_AT="${COMPLETED_AT:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"
RESTORE_RECEIPT="${RESTORE_RECEIPT:-${BACKUP_MANIFEST%.manifest.json}.restore-${POSTGRES_DB}-$(date -u +%Y%m%dT%H%M%SZ).json}"
TARGET_CREATED=0
RESTORE_SUCCEEDED=0
VERIFY_TOC=""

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

is_protected_database() {
  local item
  local values="${PROTECTED_DATABASES},"
  while [[ -n "${values}" ]]; do
    item="${values%%,*}"
    values="${values#*,}"
    [[ -z "${item}" ]] && continue
    [[ "${POSTGRES_DB}" == "${item}" ]] && return 0
  done
  return 1
}

container_psql() {
  local database="$1"
  local query="$2"
  docker exec "${POSTGRES_CONTAINER}" psql -X -A -t -v ON_ERROR_STOP=1 \
    -U "${POSTGRES_USER}" -d "${database}" -c "${query}"
}

manifest_field() {
  local name="$1"
  local args=(field --manifest "${BACKUP_MANIFEST}")
  [[ -n "${BACKUP_FILE}" ]] && args+=(--backup-file "${BACKUP_FILE}")
  args+=("${name}")
  python3 "${MANIFEST_TOOL}" "${args[@]}"
}

cleanup_failed_target() {
  local status=$?
  if [[ -n "${VERIFY_TOC}" && -f "${VERIFY_TOC}" && ! -L "${VERIFY_TOC}" ]]; then
    rm -f "${VERIFY_TOC}"
  fi
  if [[ "${status}" -ne 0 && "${TARGET_CREATED}" -eq 1 && "${RESTORE_SUCCEEDED}" -eq 0 ]]; then
    if docker exec "${POSTGRES_CONTAINER}" dropdb --if-exists \
      -U "${POSTGRES_USER}" "${POSTGRES_DB}" >/dev/null 2>&1; then
      echo "已清理失败恢复创建的隔离数据库：${POSTGRES_DB}" >&2
    else
      echo "错误：无法清理失败恢复创建的隔离数据库：${POSTGRES_DB}" >&2
    fi
  fi
  return "${status}"
}
trap cleanup_failed_target EXIT

validate_identifier POSTGRES_DB "${POSTGRES_DB}"
validate_identifier POSTGRES_USER "${POSTGRES_USER}"
is_protected_database && fail "拒绝恢复到受保护数据库：${POSTGRES_DB}"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
  echo "postgres restore dry run"
  echo "verify manifest and SHA-256: ${BACKUP_MANIFEST}"
  echo "require CONFIRM_RESTORE=restore:${POSTGRES_DB}"
  echo "require new empty target database: ${POSTGRES_DB}"
  echo "docker exec ${POSTGRES_CONTAINER} createdb --template=template0 -U ${POSTGRES_USER} ${POSTGRES_DB}"
  echo "stream custom dump to pg_restore --exit-on-error --no-owner --no-privileges"
  echo "verify Alembic revision and table count, then write immutable restore receipt"
  exit 0
fi

[[ "${CONFIRM_RESTORE:-}" == "restore:${POSTGRES_DB}" ]] ||
  fail "必须设置 CONFIRM_RESTORE=restore:${POSTGRES_DB} 才能执行恢复"
[[ -f "${BACKUP_MANIFEST}" && ! -L "${BACKUP_MANIFEST}" ]] ||
  fail "manifest 不存在或不是普通文件：${BACKUP_MANIFEST}"
[[ ! -e "${RESTORE_RECEIPT}" && ! -L "${RESTORE_RECEIPT}" ]] ||
  fail "拒绝覆盖已有恢复 receipt：${RESTORE_RECEIPT}"

VERIFY_ARGS=(verify --manifest "${BACKUP_MANIFEST}")
[[ -n "${BACKUP_FILE}" ]] && VERIFY_ARGS+=(--backup-file "${BACKUP_FILE}")
python3 "${MANIFEST_TOOL}" "${VERIFY_ARGS[@]}" >/dev/null
BACKUP_FILE="$(manifest_field backup_path)"
SOURCE_DB="$(manifest_field source_database)"
SOURCE_MAJOR="$(manifest_field source_server_major)"
SOURCE_ALEMBIC="$(manifest_field source_alembic_revision)"
SOURCE_TABLE_COUNT="$(manifest_field source_table_count)"
SOURCE_TOC_COUNT="$(manifest_field toc_entry_count)"
SOURCE_TOC_SHA256="$(manifest_field toc_sha256)"
[[ "${POSTGRES_DB}" != "${SOURCE_DB}" ]] || fail "恢复目标不得与 manifest 源数据库相同：${SOURCE_DB}"

[[ "$(docker inspect --format '{{.State.Running}}' "${POSTGRES_CONTAINER}" 2>/dev/null)" == "true" ]] ||
  fail "PostgreSQL 容器不存在或未运行：${POSTGRES_CONTAINER}"
TARGET_VERSION_NUM="$(container_psql postgres "SHOW server_version_num")"
TARGET_MAJOR="$((TARGET_VERSION_NUM / 10000))"
if [[ "${TARGET_MAJOR}" != "${SOURCE_MAJOR}" && "${ALLOW_POSTGRES_MAJOR_UPGRADE:-0}" != "1" ]]; then
  fail "PostgreSQL major 不兼容：备份=${SOURCE_MAJOR} 目标=${TARGET_MAJOR}；必须先完成独立升级演练"
fi
VERIFY_TOC="${BACKUP_MANIFEST}.toc.verify-$$"
[[ ! -e "${VERIFY_TOC}" && ! -L "${VERIFY_TOC}" ]] || fail "TOC 校验临时文件已存在：${VERIFY_TOC}"
set -o noclobber
docker exec -i "${POSTGRES_CONTAINER}" pg_restore --list <"${BACKUP_FILE}" >"${VERIFY_TOC}"
ACTUAL_TOC_COUNT="$(awk '!/^;/ && NF {count++} END {print count+0}' "${VERIFY_TOC}")"
ACTUAL_TOC_SHA256="$(python3 "${MANIFEST_TOOL}" checksum "${VERIFY_TOC}")"
[[ "${ACTUAL_TOC_COUNT}" == "${SOURCE_TOC_COUNT}" ]] ||
  fail "备份 TOC 条目数量不一致：manifest=${SOURCE_TOC_COUNT} actual=${ACTUAL_TOC_COUNT}"
[[ "${ACTUAL_TOC_SHA256}" == "${SOURCE_TOC_SHA256}" ]] ||
  fail "备份 TOC fingerprint 与 manifest 不一致"
[[ -z "$(container_psql postgres "SELECT 1 FROM pg_database WHERE datname = '${POSTGRES_DB}'")" ]] ||
  fail "恢复目标已存在；脚本只允许创建新的隔离数据库：${POSTGRES_DB}"

docker exec "${POSTGRES_CONTAINER}" createdb --template=template0 \
  -U "${POSTGRES_USER}" "${POSTGRES_DB}"
TARGET_CREATED=1
docker exec -i "${POSTGRES_CONTAINER}" pg_restore \
  --exit-on-error --no-owner --no-privileges \
  -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" <"${BACKUP_FILE}"

TARGET_TABLE_COUNT="$(container_psql "${POSTGRES_DB}" "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r' AND n.nspname NOT IN ('pg_catalog','information_schema')")"
[[ "${TARGET_TABLE_COUNT}" == "${SOURCE_TABLE_COUNT}" ]] ||
  fail "恢复后表数量不一致：备份=${SOURCE_TABLE_COUNT} 目标=${TARGET_TABLE_COUNT}"
TARGET_ALEMBIC=""
TARGET_ALEMBIC_EXISTS="$(container_psql "${POSTGRES_DB}" "SELECT CASE WHEN to_regclass('public.alembic_version') IS NULL THEN 0 ELSE 1 END")"
if [[ "${TARGET_ALEMBIC_EXISTS}" == "1" ]]; then
  TARGET_ALEMBIC="$(container_psql "${POSTGRES_DB}" "SELECT version_num FROM public.alembic_version LIMIT 1")"
fi
[[ "${TARGET_ALEMBIC}" == "${SOURCE_ALEMBIC}" ]] ||
  fail "恢复后 Alembic revision 不一致：备份=${SOURCE_ALEMBIC:-空} 目标=${TARGET_ALEMBIC:-空}"

python3 "${MANIFEST_TOOL}" receipt \
  --output "${RESTORE_RECEIPT}" \
  --manifest "${BACKUP_MANIFEST}" \
  --backup-file "${BACKUP_FILE}" \
  --completed-at "${COMPLETED_AT}" \
  --target-database "${POSTGRES_DB}" \
  --target-server-version-num "${TARGET_VERSION_NUM}" \
  --alembic-revision "${TARGET_ALEMBIC}" \
  --table-count "${TARGET_TABLE_COUNT}" >/dev/null
RESTORE_SUCCEEDED=1
echo "PostgreSQL 隔离恢复完成：${POSTGRES_DB}"
echo "恢复 receipt 已写入：${RESTORE_RECEIPT}"
