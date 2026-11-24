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

python3 - "${ROOT_DIR}/.github/ci-policy.json" "${TMP_DIR}" <<'PYTHON'
import json
import sys
from datetime import date, timedelta
from pathlib import Path

policy = json.loads(Path(sys.argv[1]).read_text())
root = Path(sys.argv[2])

def save(name, value):
    (root / name).write_text(json.dumps(value))

audit = policy["npm_audit"]
review = date.fromisoformat(audit["review_by"])
(root / "audit-observed").write_text(audit["observed_at"])
(root / "audit-expired").write_text(str(review + timedelta(days=1)))
base = {
    "auditReportVersion": 2,
    "vulnerabilities": {},
    "metadata": {
        "vulnerabilities": dict.fromkeys(("info", "low", "moderate", "high", "critical", "total"), 0),
    },
}
save("audit-ok.json", base)
save("audit-incomplete.json", {k: v for k, v in base.items() if k != "vulnerabilities"})

audit["allowed_packages"] = {"audit-fixture": "moderate"}
audit["allowed_advisories"] = [
    {"source": 98701, "severity": "moderate", "url": "https://example.com/advisories/98701"},
]
audit["maximum_counts"].update(moderate=1, total=1)
save("audit-fixture-policy.json", policy)
base["metadata"]["vulnerabilities"].update(moderate=1, total=1)
base["vulnerabilities"]["audit-fixture"] = {"severity": "moderate", "via": audit["allowed_advisories"].copy()}
save("audit-registered.json", base)
base["vulnerabilities"]["audit-fixture"]["via"].append({"source": 98702, "severity": "moderate"})
save("audit-new.json", base)
PYTHON

observed="$(cat "${TMP_DIR}/audit-observed")"
expired="$(cat "${TMP_DIR}/audit-expired")"
python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-ok.json" \
  --today "${observed}" >/dev/null
python3 "${VERIFY}" audit --policy "${TMP_DIR}/audit-fixture-policy.json" \
  --audit-report "${TMP_DIR}/audit-registered.json" --today "${observed}" >/dev/null
if python3 "${VERIFY}" audit --policy "${TMP_DIR}/audit-fixture-policy.json" \
  --audit-report "${TMP_DIR}/audit-new.json" --today "${observed}" >/dev/null 2>&1; then
  fail "未登记 advisory 应阻断 audit 门禁"
fi
if python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-registered.json" \
  --today "${observed}" >/dev/null 2>&1; then
  fail "零风险基线应拒绝未登记 package"
fi
if python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-incomplete.json" \
  --today "${observed}" >/dev/null 2>&1; then
  fail "不完整的审计报告应阻断 audit 门禁"
fi
if python3 "${VERIFY}" audit --audit-report "${TMP_DIR}/audit-ok.json" \
  --today "${expired}" >/dev/null 2>&1; then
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
