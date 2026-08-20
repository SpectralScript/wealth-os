#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERIFY="${ROOT_DIR}/scripts/verify_wealth_os_frontend_api_contract.py"
FIXTURE_ROOT="$(mktemp -d)"
SOURCE_DIR="${FIXTURE_ROOT}/apps/web/src/lib/api"
SOURCE_FILE="${SOURCE_DIR}/sample.ts"

cleanup() {
  rm -rf "${FIXTURE_ROOT}"
}
trap cleanup EXIT

fail() {
  echo "测试失败：$*" >&2
  exit 1
}

mkdir -p "${FIXTURE_ROOT}/apps/api" "${SOURCE_DIR}"
python3 - "${FIXTURE_ROOT}/apps/api/openapi-schema-manifest.json" <<'PY'
import json
import sys

document = {
    "paths": {
        "/api/v1/items": {"post": {}},
        "/api/v1/items/{item_id}/detail": {"get": {}},
        "/api/v1/tree/branch": {"get": {}},
    }
}
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    json.dump(document, handle)
PY

printf '%s\n' 'getJson(`/api/v1/items/${itemId}/detail`);' >"${SOURCE_FILE}"
python3 "${VERIFY}" --repository-root "${FIXTURE_ROOT}" >/dev/null

expect_failure() {
  local label="$1"
  local expected="$2"
  local source="$3"
  local output="${FIXTURE_ROOT}/${label}.log"
  printf '%s\n' "${source}" >"${SOURCE_FILE}"
  if python3 "${VERIFY}" --repository-root "${FIXTURE_ROOT}" >"${output}" 2>&1; then
    fail "${label} 应被契约门禁阻断"
  fi
  grep -F "${expected}" "${output}" >/dev/null || fail "${label} 缺少预期错误：${expected}"
}

expect_failure \
  "template-suffix" \
  "完整 API 路径未由 OpenAPI 发布" \
  'getJson(`/api/v1/items/${itemId}/missing`);'
expect_failure \
  "wrong-method" \
  "GET /api/v1/items 未由 OpenAPI 发布" \
  'getJson("/api/v1/items");'
expect_failure \
  "dynamic-path" \
  "路径不是可静态审计的字符串" \
  'getJson(path);'
expect_failure \
  "prefix-only" \
  "完整 API 路径未由 OpenAPI 发布" \
  'const endpoint = "/api/v1/tree";'

echo "WealthOS 前端 API 契约负向门禁测试通过。"
