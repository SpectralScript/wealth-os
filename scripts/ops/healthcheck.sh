#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENVIRONMENT="${1:-production}"

if (($#)); then
	shift
fi

echo "提示：healthcheck.sh 已迁移到统一管理入口。" >&2
exec "${ROOT_DIR}/scripts/wealth-quant" "${ENVIRONMENT}" health "$@"
