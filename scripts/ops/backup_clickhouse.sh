#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="${BACKUP_ROOT:-/backups/wealth-os}"
CLICKHOUSE_CONTAINER="${CLICKHOUSE_CONTAINER:-wealth-os-development-clickhouse-1}"
CLICKHOUSE_DB="${CLICKHOUSE_DB:-wealth_os}"
TIMESTAMP="${TIMESTAMP:-$(date -u +%Y%m%dT%H%M%SZ)}"
BACKUP_DIR="${BACKUP_ROOT}/clickhouse"
BACKUP_NAME="${BACKUP_NAME:-${CLICKHOUSE_DB}-${TIMESTAMP}}"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
	echo "clickhouse backup dry run"
	echo "mkdir -p ${BACKUP_DIR}"
	echo "docker exec ${CLICKHOUSE_CONTAINER} clickhouse-client --query \"BACKUP DATABASE ${CLICKHOUSE_DB} TO Disk('backups', '${BACKUP_NAME}')\""
	exit 0
fi

mkdir -p "${BACKUP_DIR}"
docker exec "${CLICKHOUSE_CONTAINER}" clickhouse-client --query "BACKUP DATABASE ${CLICKHOUSE_DB} TO Disk('backups', '${BACKUP_NAME}')"
echo "clickhouse backup requested: ${BACKUP_NAME}"
