# 备份与恢复

类型：运行手册
状态：维护中
最后核验：2026-08-12
适用环境：staging、production；development/test 用于隔离演练

备份只有在完成恢复验证后才可信。当前 PostgreSQL 流程生成 custom dump、不可变 manifest 和
恢复 receipt；它不包含对象存储、配置、secret、Redis 或 cluster role。完整覆盖和演练证据见
[PostgreSQL 备份恢复基线](../project/wealth-os-backup-restore-baseline.md)。

## 安全前置条件

- 精确确认环境、容器、源数据库、目标数据库和备份目录；先运行 dry run。
- 备份目录必须是非符号链接目录并采用最小权限。dump、manifest 和 receipt 必须保持 `0600`。
- 恢复只能指向不存在的新隔离数据库；脚本不会 drop 或覆盖已有数据库。
- production 恢复需对精确环境、manifest、目标、代码版本和维护窗口另行取得授权。
- secret 只通过安全 env file/secret manager 提供，不写入命令历史、日志、manifest 或 Git。

## PostgreSQL 备份

先 dry run：

```bash
DRY_RUN=1 \
BACKUP_ROOT=/backups/wealth-os \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_quant \
POSTGRES_USER=wealth_quant \
BACKUP_RETENTION_CLASS=migration-baseline \
bash scripts/ops/backup_postgres.sh
```

确认输出后去掉 `DRY_RUN=1` 执行。预期在 `${BACKUP_ROOT}/postgres` 生成：

- `<database>-<UTC timestamp>.dump`：PostgreSQL custom dump；
- 同名 `.dump.manifest.json`：大小、SHA-256、server/Alembic/表数量/TOC 和保留类别。

脚本拒绝覆盖同名文件。备份成功后立即自校验；也可独立复验：

```bash
python3 scripts/ops/postgres_backup_manifest.py verify \
  --manifest /backups/wealth-os/postgres/wealth_quant-example.dump.manifest.json
```

保留类别只登记意图，不执行删除。备份的保留时长、异地复制、WORM 和销毁需由外部备份系统明确
配置；不得用同步镜像代替独立备份。

## PostgreSQL 隔离恢复

先 dry run：

```bash
DRY_RUN=1 \
BACKUP_MANIFEST=/backups/wealth-os/postgres/wealth_quant-example.dump.manifest.json \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_os_restore_20260812 \
POSTGRES_USER=wealth_quant \
bash scripts/ops/restore_postgres.sh
```

确认目标不存在后，使用精确确认值执行：

```bash
BACKUP_MANIFEST=/backups/wealth-os/postgres/wealth_quant-example.dump.manifest.json \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_os_restore_20260812 \
POSTGRES_USER=wealth_quant \
CONFIRM_RESTORE=restore:wealth_os_restore_20260812 \
bash scripts/ops/restore_postgres.sh
```

脚本按顺序验证 manifest/SHA-256、TOC fingerprint、目标 PostgreSQL major 和目标不存在，随后从
`template0` 创建数据库。成功后要求用户表数与 Alembic revision 精确一致，并写入不可变 receipt。
如果 `pg_restore` 或后置核验失败，只清理本次刚创建的目标，备份和源库保持不变。

应用级验收还应在隔离配置中检查关键业务计数/hash、代表性查询和只读 API。manifest 不包含 Git
代码；运行应用前必须切换到其 Alembic revision 对应的代码/镜像。

## 本地与 CI 演练

快速、无真实 Docker 数据的负向测试：

```bash
bash scripts/tests/test_postgres_backup_restore.sh
```

完整隔离 Compose 演练：

```bash
./scripts/wealth-os-ci backup
```

完整演练会创建专用 project/volume、迁移合成数据库到 head、验证三类错误输入、连续恢复两次并
清理资源。可机读报告、manifest 和 receipt 在该次临时演练目录中产生；正式迁移应把对应证据复制
到受控、不可变的操作记录系统。

## 对象存储、配置与其它数据

- PostgreSQL dump 不包含 MinIO/S3 或 local artifact volume。`sync_minio.sh` 的 mirror 不是 T05
  已验证的恢复链，必须另建版本化/不可变对象备份与恢复演练。
- env file、secret、角色/grant、TLS、监控配置和镜像不进入数据库备份，必须由配置管理和 secret
  manager 恢复。
- Redis 是可重建运行状态，不在本基线备份；恢复后应重新排队或按业务恢复契约处理未完成任务。
- 当前主运行栈未启用 ClickHouse；旧 `backup_clickhouse.sh` 不构成可恢复证据。

## 故障处理

- checksum/TOC 不一致：隔离该备份，保留原文件和 manifest，不尝试恢复或修补 manifest。
- PostgreSQL major 不一致：先在隔离环境完成升级演练；不要直接使用
  `ALLOW_POSTGRES_MAJOR_UPGRADE=1` 绕过验证。
- 目标已存在：换用新目标名；脚本不会替用户删除或覆盖数据库。
- 部分恢复失败：确认脚本报告已清理精确目标；若清理失败，停止并人工处置，不用更强的批量删除。
- 备份失败：发布流程必须停止并保留现场；修复容量、连接或权限后生成新时间戳备份。

部署流程见[部署手册](deployment.md)，恢复相关发布检查见[发布验收](release-validation.md)。
