# 备份和恢复

更新时间：2026-05-17

M10 已提供家庭服务器可审查的备份、恢复和同步脚本，当前作为 `v0.13.0` 大版本部署基线的一部分。脚本默认从环境变量读取容器名、数据库名和备份路径，不提交真实凭据。

## PostgreSQL 备份

```bash
BACKUP_ROOT=/backups/wealth-quant \
POSTGRES_CONTAINER=wealth-quant-postgres-1 \
POSTGRES_DB=wealth_quant \
POSTGRES_USER=wealth_quant \
bash scripts/ops/backup_postgres.sh
```

Dry run：

```bash
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
```

## PostgreSQL 恢复演练

恢复脚本默认恢复到 `wealth_quant_restore`，避免覆盖生产库。只有显式设置 `POSTGRES_DB` 时才会恢复到其它库。

```bash
BACKUP_FILE=/backups/wealth-quant/postgres/wealth_quant-example.sql.gz \
POSTGRES_CONTAINER=wealth-quant-postgres-1 \
POSTGRES_DB=wealth_quant_restore \
POSTGRES_USER=wealth_quant \
bash scripts/ops/restore_postgres.sh
```

## ClickHouse 备份

```bash
CLICKHOUSE_CONTAINER=wealth-quant-clickhouse-1 \
CLICKHOUSE_DB=wealth_quant \
bash scripts/ops/backup_clickhouse.sh
```

ClickHouse 服务需要提前配置可写的 `backups` disk；生产启用前必须做一次恢复演练。

## MinIO 同步

```bash
MINIO_ALIAS=wealth-quant \
MINIO_SOURCE=wealth-quant/wealth-quant \
MINIO_TARGET=/backups/wealth-quant/minio \
bash scripts/ops/sync_minio.sh
```

执行前需要在宿主机配置好 `mc alias`。默认使用 `mc mirror --overwrite`。

## 健康检查

```bash
API_HEALTH_URL=http://localhost:8000/health \
WEB_HEALTH_URL=http://localhost:3000 \
bash scripts/ops/healthcheck.sh
```
