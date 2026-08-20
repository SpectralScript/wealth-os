#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERIFY="${ROOT_DIR}/scripts/verify_wealth_os_ci.py"
TMP_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

fail() {
  echo "测试失败：$*" >&2
  exit 1
}

python3 "${VERIFY}" policy >/dev/null

python3 - "${TMP_DIR}/audit-ok.json" "${TMP_DIR}/audit-new.json" <<'PY'
import json
import sys

base = {
    "auditReportVersion": 2,
    "vulnerabilities": {
        "postcss": {
            "name": "postcss",
            "severity": "high",
            "isDirect": False,
            "via": [{"source": 1117015, "severity": "moderate"}],
        }
    },
    "metadata": {
        "vulnerabilities": {
            "info": 0,
            "low": 0,
            "moderate": 0,
            "high": 1,
            "critical": 0,
            "total": 1,
        }
    },
}
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    json.dump(base, handle)
base["vulnerabilities"]["postcss"]["via"].append(
    {"source": 9999999, "severity": "high"}
)
with open(sys.argv[2], "w", encoding="utf-8") as handle:
    json.dump(base, handle)
PY

python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-ok.json" \
  --today 2026-08-12 >/dev/null
if python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-new.json" \
  --today 2026-08-12 >/dev/null 2>&1; then
  fail "未登记 advisory 应阻断 audit 门禁"
fi
if python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-ok.json" \
  --today 2026-09-16 >/dev/null 2>&1; then
  fail "超过 review_by 的风险登记应阻断 audit 门禁"
fi

python3 - "${TMP_DIR}/junit-ok.xml" "${TMP_DIR}/junit-new.xml" <<'PY'
import sys

ok = """<?xml version='1.0' encoding='utf-8'?>
<testsuites><testsuite tests='1' skipped='0'>
<testcase classname='tests.test_health' name='test_health'/>
</testsuite></testsuites>
"""
bad = """<?xml version='1.0' encoding='utf-8'?>
<testsuites><testsuite tests='1' skipped='1'>
<testcase classname='tests.test_unregistered_platform_condition' name='test_skip'>
<skipped message='未登记的平台条件'/>
</testcase></testsuite></testsuites>
"""
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    handle.write(ok)
with open(sys.argv[2], "w", encoding="utf-8") as handle:
    handle.write(bad)
PY

python3 "${VERIFY}" junit --junit "${TMP_DIR}/junit-ok.xml" \
  --scope api-core --platform linux-amd64 >/dev/null
if python3 "${VERIFY}" junit --junit "${TMP_DIR}/junit-new.xml" \
  --scope api-core --platform linux-amd64 >/dev/null 2>&1; then
  fail "未登记 pytest skip 应阻断门禁"
fi

echo "WealthOS CI policy 负向门禁测试通过。"
