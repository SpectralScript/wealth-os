#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="${BACKUP_ROOT:-/backups/wealth-quant}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-wealth-quant-postgres-1}"
POSTGRES_DB="${POSTGRES_DB:-wealth_quant}"
POSTGRES_USER="${POSTGRES_USER:-wealth_quant}"
TIMESTAMP="${TIMESTAMP:-$(date -u +%Y%m%dT%H%M%SZ)}"
BACKUP_DIR="${BACKUP_ROOT}/postgres"
BACKUP_FILE="${BACKUP_FILE:-${BACKUP_DIR}/${POSTGRES_DB}-${TIMESTAMP}.sql.gz}"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
	echo "postgres backup dry run"
	echo "mkdir -p ${BACKUP_DIR}"
	echo "docker exec ${POSTGRES_CONTAINER} pg_dump -U ${POSTGRES_USER} -d ${POSTGRES_DB} | gzip > ${BACKUP_FILE}"
	exit 0
fi

mkdir -p "${BACKUP_DIR}"
docker exec "${POSTGRES_CONTAINER}" pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" | gzip > "${BACKUP_FILE}"
echo "postgres backup written: ${BACKUP_FILE}"
