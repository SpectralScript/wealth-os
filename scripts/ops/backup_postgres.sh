#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST_TOOL="${SCRIPT_DIR}/postgres_backup_manifest.py"
BACKUP_ROOT="${BACKUP_ROOT:-/backups/wealth-os}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-wealth-os-development-postgres-1}"
POSTGRES_DB="${POSTGRES_DB:-wealth_os}"
POSTGRES_USER="${POSTGRES_USER:-wealth_os}"
TIMESTAMP="${TIMESTAMP:-$(date -u +%Y%m%dT%H%M%SZ)}"
CREATED_AT="${CREATED_AT:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"
BACKUP_RETENTION_CLASS="${BACKUP_RETENTION_CLASS:-migration-baseline}"
BACKUP_DIR="${BACKUP_ROOT}/postgres"
BACKUP_FILE="${BACKUP_FILE:-${BACKUP_DIR}/${POSTGRES_DB}-${TIMESTAMP}.dump}"
BACKUP_MANIFEST="${BACKUP_MANIFEST:-${BACKUP_FILE}.manifest.json}"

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

validate_inputs() {
  [[ -n "${BACKUP_ROOT}" && "${BACKUP_ROOT}" != "/" ]] || fail "BACKUP_ROOT 不得为空或为根目录"
  validate_identifier POSTGRES_DB "${POSTGRES_DB}"
  validate_identifier POSTGRES_USER "${POSTGRES_USER}"
  [[ "${TIMESTAMP}" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || fail "TIMESTAMP 必须为 YYYYMMDDTHHMMSSZ"
  [[ "${CREATED_AT}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] ||
    fail "CREATED_AT 必须为 UTC 秒级时间"
  [[ "${BACKUP_FILE}" == "${BACKUP_DIR}/"* && "${BACKUP_FILE}" == *.dump ]] ||
    fail "BACKUP_FILE 必须位于 ${BACKUP_DIR} 且使用 .dump 后缀"
  [[ "${BACKUP_MANIFEST}" == "${BACKUP_FILE}.manifest.json" ]] ||
    fail "BACKUP_MANIFEST 必须是 BACKUP_FILE.manifest.json"
  case "${BACKUP_RETENTION_CLASS}" in
    migration-baseline|daily|weekly|monthly|legal-hold) ;;
    *) fail "BACKUP_RETENTION_CLASS 不受支持：${BACKUP_RETENTION_CLASS}" ;;
  esac
}

container_psql() {
  local database="$1"
  local query="$2"
  docker exec "${POSTGRES_CONTAINER}" psql -X -A -t -v ON_ERROR_STOP=1 \
    -U "${POSTGRES_USER}" -d "${database}" -c "${query}"
}

validate_inputs

if [[ "${DRY_RUN:-0}" == "1" ]]; then
  echo "postgres backup dry run"
  echo "mkdir -p ${BACKUP_DIR}"
  echo "docker exec ${POSTGRES_CONTAINER} pg_dump --format=custom --compress=9 --no-owner --no-privileges -U ${POSTGRES_USER} -d ${POSTGRES_DB} > ${BACKUP_FILE}"
  echo "write immutable manifest ${BACKUP_MANIFEST} with SHA-256, PostgreSQL/Alembic metadata, TOC fingerprint and retention class ${BACKUP_RETENTION_CLASS}"
  exit 0
fi

umask 077
mkdir -p "${BACKUP_DIR}"
[[ -d "${BACKUP_DIR}" && ! -L "${BACKUP_DIR}" ]] || fail "备份目录必须是非符号链接目录：${BACKUP_DIR}"
[[ ! -e "${BACKUP_FILE}" && ! -L "${BACKUP_FILE}" ]] || fail "拒绝覆盖已有备份：${BACKUP_FILE}"
[[ ! -e "${BACKUP_MANIFEST}" && ! -L "${BACKUP_MANIFEST}" ]] || fail "拒绝覆盖已有 manifest：${BACKUP_MANIFEST}"
[[ "$(docker inspect --format '{{.State.Running}}' "${POSTGRES_CONTAINER}" 2>/dev/null)" == "true" ]] ||
  fail "PostgreSQL 容器不存在或未运行：${POSTGRES_CONTAINER}"
[[ "$(container_psql postgres "SELECT 1 FROM pg_database WHERE datname = '${POSTGRES_DB}'")" == "1" ]] ||
  fail "源数据库不存在：${POSTGRES_DB}"

PARTIAL_DUMP="${BACKUP_FILE}.partial-$$"
PARTIAL_TOC="${BACKUP_FILE}.toc.partial-$$"
PARTIAL_MANIFEST="${BACKUP_MANIFEST}.partial-$$"
for partial in "${PARTIAL_DUMP}" "${PARTIAL_TOC}" "${PARTIAL_MANIFEST}"; do
  [[ ! -e "${partial}" && ! -L "${partial}" ]] || fail "临时文件已存在：${partial}"
done
cleanup_partial() {
  rm -f "${PARTIAL_DUMP}" "${PARTIAL_TOC}" "${PARTIAL_MANIFEST}"
}
trap cleanup_partial EXIT
set -o noclobber

docker exec "${POSTGRES_CONTAINER}" pg_dump \
  --format=custom --compress=9 --no-owner --no-privileges \
  -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" >"${PARTIAL_DUMP}"
[[ -s "${PARTIAL_DUMP}" ]] || fail "pg_dump 生成了空备份"
docker exec -i "${POSTGRES_CONTAINER}" pg_restore --list <"${PARTIAL_DUMP}" >"${PARTIAL_TOC}"
[[ -s "${PARTIAL_TOC}" ]] || fail "pg_restore 无法读取备份 TOC"

SERVER_VERSION_NUM="$(container_psql "${POSTGRES_DB}" "SHOW server_version_num")"
DATABASE_SIZE_BYTES="$(container_psql "${POSTGRES_DB}" "SELECT pg_database_size(current_database())")"
TABLE_COUNT="$(container_psql "${POSTGRES_DB}" "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r' AND n.nspname NOT IN ('pg_catalog','information_schema')")"
ALEMBIC_EXISTS="$(container_psql "${POSTGRES_DB}" "SELECT CASE WHEN to_regclass('public.alembic_version') IS NULL THEN 0 ELSE 1 END")"
ALEMBIC_REVISION=""
if [[ "${ALEMBIC_EXISTS}" == "1" ]]; then
  ALEMBIC_REVISION="$(container_psql "${POSTGRES_DB}" "SELECT version_num FROM public.alembic_version LIMIT 1")"
fi
TOC_ENTRY_COUNT="$(awk '!/^;/ && NF {count++} END {print count+0}' "${PARTIAL_TOC}")"
((TOC_ENTRY_COUNT > 0)) || fail "备份 TOC 没有对象条目"

python3 "${MANIFEST_TOOL}" create \
  --output "${PARTIAL_MANIFEST}" \
  --backup-file "${PARTIAL_DUMP}" \
  --backup-name "$(basename "${BACKUP_FILE}")" \
  --toc-file "${PARTIAL_TOC}" \
  --created-at "${CREATED_AT}" \
  --database "${POSTGRES_DB}" \
  --user "${POSTGRES_USER}" \
  --server-version-num "${SERVER_VERSION_NUM}" \
  --alembic-revision "${ALEMBIC_REVISION}" \
  --database-size-bytes "${DATABASE_SIZE_BYTES}" \
  --table-count "${TABLE_COUNT}" \
  --toc-entry-count "${TOC_ENTRY_COUNT}" \
  --retention-class "${BACKUP_RETENTION_CLASS}" >/dev/null

mv "${PARTIAL_DUMP}" "${BACKUP_FILE}"
mv "${PARTIAL_MANIFEST}" "${BACKUP_MANIFEST}"
chmod 600 "${BACKUP_FILE}" "${BACKUP_MANIFEST}"
python3 "${MANIFEST_TOOL}" verify --manifest "${BACKUP_MANIFEST}" >/dev/null
echo "PostgreSQL 备份已写入：${BACKUP_FILE}"
echo "不可变 manifest 已写入：${BACKUP_MANIFEST}"
