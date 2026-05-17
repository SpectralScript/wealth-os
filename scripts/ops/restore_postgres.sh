#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="${BACKUP_ROOT:-/backups/wealth-quant}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-wealth-quant-postgres-1}"
POSTGRES_DB="${POSTGRES_DB:-wealth_quant_restore}"
POSTGRES_USER="${POSTGRES_USER:-wealth_quant}"
BACKUP_FILE="${BACKUP_FILE:-${BACKUP_ROOT}/postgres/example.sql.gz}"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
	echo "postgres restore dry run"
	echo "docker exec ${POSTGRES_CONTAINER} dropdb --if-exists -U ${POSTGRES_USER} ${POSTGRES_DB}"
	echo "docker exec ${POSTGRES_CONTAINER} createdb -U ${POSTGRES_USER} ${POSTGRES_DB}"
	echo "gzip -dc ${BACKUP_FILE} | docker exec -i ${POSTGRES_CONTAINER} psql -U ${POSTGRES_USER} -d ${POSTGRES_DB}"
	exit 0
fi

if [[ ! -f "${BACKUP_FILE}" ]]; then
	echo "backup file not found: ${BACKUP_FILE}" >&2
	exit 1
fi

docker exec "${POSTGRES_CONTAINER}" dropdb --if-exists -U "${POSTGRES_USER}" "${POSTGRES_DB}"
docker exec "${POSTGRES_CONTAINER}" createdb -U "${POSTGRES_USER}" "${POSTGRES_DB}"
gzip -dc "${BACKUP_FILE}" | docker exec -i "${POSTGRES_CONTAINER}" psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"
echo "postgres restore completed: ${POSTGRES_DB}"
