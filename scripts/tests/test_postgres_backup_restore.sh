#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_SCRIPT="${ROOT_DIR}/scripts/ops/backup_postgres.sh"
RESTORE_SCRIPT="${ROOT_DIR}/scripts/ops/restore_postgres.sh"
MANIFEST_TOOL="${ROOT_DIR}/scripts/ops/postgres_backup_manifest.py"
TMP_DIR="$(mktemp -d)"
FAKE_BIN="${TMP_DIR}/bin"
DOCKER_LOG="${TMP_DIR}/docker.log"
DOCKER_STATE="${TMP_DIR}/docker.state"
LAST_OUTPUT=""
LAST_STATUS=0

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT
mkdir -p "${FAKE_BIN}"

cat >"${FAKE_BIN}/docker" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"${FAKE_DOCKER_LOG}"

if [[ "$1" == "inspect" ]]; then
  printf 'true\n'
  exit 0
fi

[[ "$1" == "exec" ]] || exit 64
shift
if [[ "${1:-}" == "-i" ]]; then
  shift
fi
container="$1"
shift
command="$1"
shift

case "${command}" in
  psql)
    query="${*: -1}"
    database=""
    previous=""
    for argument in "$@"; do
      if [[ "${previous}" == "-d" ]]; then
        database="${argument}"
      fi
      previous="${argument}"
    done
    case "${query}" in
      *"SHOW server_version_num"*) printf '%s\n' "${FAKE_SERVER_VERSION_NUM:-160011}" ;;
      *"SELECT 1 FROM pg_database"*)
        if [[ "${query}" == *"'${FAKE_SOURCE_DB}'"* ]]; then
          printf '1\n'
        elif [[ -n "${FAKE_EXISTING_DB:-}" && "${query}" == *"'${FAKE_EXISTING_DB}'"* ]]; then
          printf '1\n'
        elif [[ -s "${FAKE_DOCKER_STATE}" ]]; then
          while IFS= read -r created; do
            [[ "${query}" == *"'${created}'"* ]] && printf '1\n'
          done <"${FAKE_DOCKER_STATE}"
        fi
        ;;
      *"pg_database_size"*) printf '4096\n' ;;
      *"FROM pg_class"*) printf '2\n' ;;
      *"to_regclass"*) printf '1\n' ;;
      *"SELECT version_num"*) printf '20260809_0116\n' ;;
      *)
        echo "unexpected fake psql query for ${database}: ${query}" >&2
        exit 65
        ;;
    esac
    ;;
  pg_dump)
    printf 'fake-postgres-custom-dump-v1\n'
    ;;
  pg_restore)
    if [[ "$*" == *"--list"* ]]; then
      consume="$(cat)"
      [[ -n "${consume}" ]] || exit 66
      printf '1; 0 0 TABLE public synthetic wealth_quant\n'
      printf '2; 0 0 TABLE DATA public synthetic wealth_quant\n'
    else
      consume="$(cat)"
      [[ -n "${consume}" ]] || exit 67
      [[ "${FAKE_RESTORE_FAIL:-0}" != "1" ]] || exit 42
    fi
    ;;
  createdb)
    target="${*: -1}"
    printf '%s\n' "${target}" >>"${FAKE_DOCKER_STATE}"
    ;;
  dropdb)
    target="${*: -1}"
    if [[ -s "${FAKE_DOCKER_STATE}" ]]; then
      temporary="${FAKE_DOCKER_STATE}.tmp"
      grep -Fvx -- "${target}" "${FAKE_DOCKER_STATE}" >"${temporary}" || true
      mv "${temporary}" "${FAKE_DOCKER_STATE}"
    fi
    ;;
  *)
    echo "unexpected fake docker exec command: ${container} ${command} $*" >&2
    exit 68
    ;;
esac
EOF
chmod +x "${FAKE_BIN}/docker"

fail() {
  echo "测试失败：$*" >&2
  exit 1
}

run_script() {
  local script="$1"
  shift
  set +e
  LAST_OUTPUT="$({
    env \
      PATH="${FAKE_BIN}:${PATH}" \
      FAKE_DOCKER_LOG="${DOCKER_LOG}" \
      FAKE_DOCKER_STATE="${DOCKER_STATE}" \
      FAKE_SOURCE_DB=wealth_os_t05_source \
      "$@" \
      bash "${script}"
  } 2>&1)"
  LAST_STATUS=$?
  set -e
}

assert_success() {
  [[ "${LAST_STATUS}" -eq 0 ]] || fail "命令应成功，状态=${LAST_STATUS}，输出：${LAST_OUTPUT}"
}

assert_failure_contains() {
  local expected="$1"
  [[ "${LAST_STATUS}" -ne 0 ]] || fail "命令应失败，实际成功"
  [[ "${LAST_OUTPUT}" == *"${expected}"* ]] ||
    fail "失败输出未包含“${expected}”：${LAST_OUTPUT}"
}

BACKUP_ROOT="${TMP_DIR}/backups"
BACKUP_FILE="${BACKUP_ROOT}/postgres/wealth_os_t05_source-20260812T010203Z.dump"
MANIFEST="${BACKUP_FILE}.manifest.json"

run_script "${BACKUP_SCRIPT}" \
  BACKUP_ROOT="${BACKUP_ROOT}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_source \
  POSTGRES_USER=wealth_quant_test \
  TIMESTAMP=20260812T010203Z \
  CREATED_AT=2026-08-12T01:02:03Z
assert_success
[[ -s "${BACKUP_FILE}" && -s "${MANIFEST}" ]] || fail "备份或 manifest 未生成"
python3 "${MANIFEST_TOOL}" verify --manifest "${MANIFEST}" >/dev/null ||
  fail "生成的 manifest 无法自校验"
python3 - "${BACKUP_FILE}" "${MANIFEST}" <<'PY'
import json
import os
import stat
import sys

for value in sys.argv[1:]:
    mode = stat.S_IMODE(os.stat(value).st_mode)
    if mode != 0o600:
        raise SystemExit(f"{value} 权限不是 0600: {mode:o}")

manifest = json.loads(open(sys.argv[2], encoding="utf-8").read())
if manifest["retention"] != {
    "class": "migration-baseline",
    "deletion": "external-explicit-only",
}:
    raise SystemExit("manifest retention 契约不正确")
PY

run_script "${BACKUP_SCRIPT}" \
  BACKUP_ROOT="${BACKUP_ROOT}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_source \
  POSTGRES_USER=wealth_quant_test \
  TIMESTAMP=20260812T010203Z \
  CREATED_AT=2026-08-12T01:02:03Z
assert_failure_contains "拒绝覆盖已有备份"

run_script "${RESTORE_SCRIPT}" \
  BACKUP_MANIFEST="${MANIFEST}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_restore_missing_confirmation \
  POSTGRES_USER=wealth_quant_test
assert_failure_contains "CONFIRM_RESTORE"

CORRUPT_FILE="${BACKUP_ROOT}/postgres/corrupt.dump"
cp "${BACKUP_FILE}" "${CORRUPT_FILE}"
printf 'X' | dd of="${CORRUPT_FILE}" bs=1 seek=0 conv=notrunc 2>/dev/null
: >"${DOCKER_LOG}"
run_script "${RESTORE_SCRIPT}" \
  BACKUP_MANIFEST="${MANIFEST}" \
  BACKUP_FILE="${CORRUPT_FILE}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_restore_corrupt \
  POSTGRES_USER=wealth_quant_test \
  CONFIRM_RESTORE=restore:wealth_os_t05_restore_corrupt
assert_failure_contains "SHA-256"
grep -F " createdb " "${DOCKER_LOG}" >/dev/null && fail "checksum 失败后不得创建数据库"

run_script "${RESTORE_SCRIPT}" \
  BACKUP_MANIFEST="${MANIFEST}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_source \
  POSTGRES_USER=wealth_quant_test \
  CONFIRM_RESTORE=restore:wealth_os_t05_source
assert_failure_contains "不得与 manifest 源数据库相同"

run_script "${RESTORE_SCRIPT}" \
  BACKUP_MANIFEST="${MANIFEST}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_restore_version \
  POSTGRES_USER=wealth_quant_test \
  CONFIRM_RESTORE=restore:wealth_os_t05_restore_version \
  FAKE_SERVER_VERSION_NUM=170001
assert_failure_contains "PostgreSQL major 不兼容"

run_script "${RESTORE_SCRIPT}" \
  BACKUP_MANIFEST="${MANIFEST}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB=wealth_os_t05_restore_existing \
  POSTGRES_USER=wealth_quant_test \
  CONFIRM_RESTORE=restore:wealth_os_t05_restore_existing \
  FAKE_EXISTING_DB=wealth_os_t05_restore_existing
assert_failure_contains "恢复目标已存在"

for suffix in first second; do
  target="wealth_os_t05_restore_${suffix}"
  receipt="${BACKUP_ROOT}/postgres/${target}.receipt.json"
  run_script "${RESTORE_SCRIPT}" \
    BACKUP_MANIFEST="${MANIFEST}" \
    POSTGRES_CONTAINER=fake-postgres \
    POSTGRES_DB="${target}" \
    POSTGRES_USER=wealth_quant_test \
    CONFIRM_RESTORE="restore:${target}" \
    COMPLETED_AT=2026-08-12T01:04:05Z \
    RESTORE_RECEIPT="${receipt}"
  assert_success
  [[ -s "${receipt}" ]] || fail "成功恢复未生成 receipt：${target}"
  python3 - "${receipt}" "${target}" <<'PY'
import json
import sys

receipt = json.loads(open(sys.argv[1], encoding="utf-8").read())
if receipt["target_database"] != sys.argv[2] or receipt["status"] != "verified":
    raise SystemExit("恢复 receipt 的 target/status 不正确")
PY
done

FAILED_TARGET=wealth_os_t05_restore_partial
FAILED_RECEIPT="${BACKUP_ROOT}/postgres/${FAILED_TARGET}.receipt.json"
: >"${DOCKER_LOG}"
run_script "${RESTORE_SCRIPT}" \
  BACKUP_MANIFEST="${MANIFEST}" \
  POSTGRES_CONTAINER=fake-postgres \
  POSTGRES_DB="${FAILED_TARGET}" \
  POSTGRES_USER=wealth_quant_test \
  CONFIRM_RESTORE="restore:${FAILED_TARGET}" \
  RESTORE_RECEIPT="${FAILED_RECEIPT}" \
  FAKE_RESTORE_FAIL=1
assert_failure_contains "已清理失败恢复创建的隔离数据库"
grep -F "dropdb --if-exists -U wealth_quant_test ${FAILED_TARGET}" "${DOCKER_LOG}" >/dev/null ||
  fail "部分恢复失败后未清理精确目标"
[[ ! -e "${FAILED_RECEIPT}" ]] || fail "失败恢复不得生成 verified receipt"

echo "PostgreSQL 备份恢复脚本测试通过。"
