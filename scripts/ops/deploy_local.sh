#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

echo "提示：deploy_local.sh 已迁移到统一管理入口。" >&2
exec "${ROOT_DIR}/scripts/wealth-quant" production deploy "$@"
