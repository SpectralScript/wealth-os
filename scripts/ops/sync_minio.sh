#!/usr/bin/env bash
set -euo pipefail

MINIO_ALIAS="${MINIO_ALIAS:-wealth-os}"
MINIO_SOURCE="${MINIO_SOURCE:-${MINIO_ALIAS}/wealthquant-artifacts}"
MINIO_TARGET="${MINIO_TARGET:-/backups/wealth-os/minio}"
MC_FLAGS="${MC_FLAGS:---overwrite}"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
	echo "minio sync dry run"
	echo "mc mirror ${MC_FLAGS} ${MINIO_SOURCE} ${MINIO_TARGET}"
	exit 0
fi

mkdir -p "${MINIO_TARGET}"
mc mirror ${MC_FLAGS} "${MINIO_SOURCE}" "${MINIO_TARGET}"
echo "minio sync completed: ${MINIO_SOURCE} -> ${MINIO_TARGET}"
