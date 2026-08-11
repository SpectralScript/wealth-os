# 备份与恢复

类型：运行手册
状态：维护中
最后核验：2026-08-10
适用环境：staging、production；development 可用于演练

备份只有在完成恢复验证后才可信。生产发布会在检测到现有 PostgreSQL 时调用备份流程，但定期备份、保留策略和恢复演练仍需单独运营。

## 安全前置条件

- 确认目标环境、容器、数据库和备份目录。
- 备份目录容量充足，访问权限最小化。
- 恢复默认使用独立数据库，禁止直接覆盖 production。
- secret 通过环境变量或安全 env file 提供，不写入命令历史、日志或 Git。

## PostgreSQL 备份

先 dry run：

```bash
DRY_RUN=1 \
BACKUP_ROOT=/backups/wealth-quant \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_quant \
POSTGRES_USER=wealth_quant \
bash scripts/ops/backup_postgres.sh
```

确认输出后去掉 `DRY_RUN=1` 执行真实备份。预期在 `${BACKUP_ROOT}/postgres` 生成压缩 SQL 文件，并且命令返回 0。

## PostgreSQL 恢复演练

恢复脚本默认目标为 `wealth_quant_restore`。显式覆盖 `POSTGRES_DB` 前必须确认不会指向生产业务库。

```bash
BACKUP_FILE=/backups/wealth-quant/postgres/wealth_quant-example.sql.gz \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_quant_restore \
POSTGRES_USER=wealth_quant \
bash scripts/ops/restore_postgres.sh
```

恢复后至少验证：

1. 目标数据库可连接。
2. Alembic revision 与备份时版本一致。
3. 关键表数量和抽样记录合理。
4. API 在隔离配置下能读取恢复库。
5. 演练日期、备份文件、校验结果和处置结论被记录。

## ClickHouse 备份

仅在启用 `analytics` profile 且已配置可写 `backups` disk 时执行：

```bash
CLICKHOUSE_CONTAINER=wealth-os-production-clickhouse-1 \
CLICKHOUSE_DB=wealth_quant \
bash scripts/ops/backup_clickhouse.sh
```

正式依赖 ClickHouse 前必须完成一次备份与恢复闭环，不能只验证备份命令退出码。

## MinIO 同步

宿主机先配置 `mc alias`，再执行：

```bash
MINIO_ALIAS=wealth-quant \
MINIO_SOURCE=wealth-quant/wealth-quant \
MINIO_TARGET=/backups/wealth-quant/minio \
bash scripts/ops/sync_minio.sh
```

脚本使用 `mc mirror --overwrite`。目标目录应具备独立保留或快照策略，避免源端误删除同步覆盖唯一副本。

## 故障处理

- 容器名不匹配：先运行 `./scripts/wealth-os <environment> ps` 获取实际服务状态；从
  WealthQuant 原地升级且尚未迁移 Compose project name 时，容器仍以
  `wealth-quant-<environment>-` 开头。
- 空备份或压缩失败：检查数据库连接、磁盘空间和文件权限，不得把零字节文件视为成功。
- 恢复版本不一致：先在隔离环境还原备份对应代码/迁移版本，再制定升级路径。
- 备份失败：production deploy 应停止并保留现场；查看脚本输出后修复，不要绕过备份继续迁移。

部署流程见[部署手册](deployment.md)，恢复相关发布检查见[发布验收](release-validation.md)。
