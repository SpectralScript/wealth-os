# 备份与恢复

类型：运行手册
状态：维护中
最后核验：2026-11-25
适用环境：staging、production；development/test 用于隔离演练

备份只有在完成恢复验证后才可信。PostgreSQL 流程生成 custom dump、完整性清单和恢复回执。
使用本地制品存储的环境可在同一停写窗口封存数据库和运行时文件。备份格式、保护规则和恢复验收
以本文及对应脚本、测试为准。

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
POSTGRES_DB=wealth_os \
POSTGRES_USER=wealth_os \
BACKUP_RETENTION_CLASS=migration-baseline \
bash scripts/ops/backup_postgres.sh
```

确认输出后去掉 `DRY_RUN=1` 执行。预期在 `${BACKUP_ROOT}/postgres` 生成：

- `<database>-<UTC timestamp>.dump`：PostgreSQL custom dump；
- 同名 `.dump.manifest.json`：大小、SHA-256、server/Alembic/表数量/TOC 和保留类别。

脚本拒绝覆盖同名文件。备份成功后立即自校验；也可独立复验：

```bash
python3 scripts/ops/postgres_backup_manifest.py verify \
  --manifest /backups/wealth-os/postgres/wealth_os-example.dump.manifest.json
```

保留类别只登记意图，不执行删除。备份的保留时长、异地复制、WORM 和销毁需由外部备份系统明确
配置；不得用同步镜像代替独立备份。

## PostgreSQL 隔离恢复

先 dry run：

```bash
DRY_RUN=1 \
BACKUP_MANIFEST=/backups/wealth-os/postgres/wealth_os-example.dump.manifest.json \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_os_restore_20260812 \
POSTGRES_USER=wealth_os \
bash scripts/ops/restore_postgres.sh
```

确认目标不存在后，使用精确确认值执行：

```bash
BACKUP_MANIFEST=/backups/wealth-os/postgres/wealth_os-example.dump.manifest.json \
POSTGRES_CONTAINER=wealth-os-production-postgres-1 \
POSTGRES_DB=wealth_os_restore_20260812 \
POSTGRES_USER=wealth_os \
CONFIRM_RESTORE=restore:wealth_os_restore_20260812 \
bash scripts/ops/restore_postgres.sh
```

脚本按顺序验证 manifest/SHA-256、TOC fingerprint、目标 PostgreSQL major 和目标不存在，随后从
`template0` 创建数据库。成功后要求用户表数与 Alembic revision 精确一致，并写入不可变 receipt。
如果 `pg_restore` 或后置核验失败，只清理本次刚创建的目标，备份和源库保持不变。

应用级验收还应在隔离配置中检查关键业务计数/hash、代表性查询和只读 API。manifest 不包含 Git
代码；运行应用前必须切换到其 Alembic revision 对应的代码/镜像。

## 本地运行时联合备份

联合备份适用于独立 PostgreSQL 加本地制品存储的部署。先记录 API 与 Worker 共同使用的 `execution_environment_id`、
WealthOS 代码版本和 PostgreSQL major。将四个目录分别映射到当前应用实际可见的本地存储，核实
`ARTIFACT_STORAGE_BACKEND=local`。按 WealthQuant 的全目录备份契约复制量化 runtime。

| 应用配置 | 备份及恢复目录 | 内容 |
| --- | --- | --- |
| `WEALTH_QUANT_RUNTIME_ROOT` | `quant` | WealthQuant 原始版本、目录、快照和技术运行资料 |
| `PROGRAM_RUN_RESULT_ROOT` | `results` | ProgramRun 回执及结果库 |
| `ARTIFACT_LOCAL_ROOT` | `artifacts` | 平台本地对象存储 |
| `STRATEGY_PACKAGE_ROOT` | `packages` | 平台管理的策略包 |

暂停 API 接收写入、调度器及其它入口；让在途 Worker 完成，停止 Worker、API 和共享这些目录的其它写入者。
确认四个目录已存在且彼此独立，备份路径的父目录已创建，并由备份进程使用的操作系统用户控制。整个捕获窗口须保持停写。

```bash
export ARTIFACT_STORAGE_BACKEND=local
export WEALTH_QUANT_RUNTIME_ROOT=/srv/wealth-os/quant
export PROGRAM_RUN_RESULT_ROOT=/srv/wealth-os/results
export ARTIFACT_LOCAL_ROOT=/srv/wealth-os/artifacts
export STRATEGY_PACKAGE_ROOT=/srv/wealth-os/packages
python3 scripts/ops/runtime_backup.py capture --quiesced \
  --execution-environment-id "$execution_environment_id" \
  --postgres-container wealth-os-source-postgres-1 --database wealth_os \
  --bundle /backups/wealth-os/runtime-20261125
```

`--quiesced` 由操作者确认停写。脚本检查捕获开始和结束时的 PostgreSQL 客户端、未终结 ProgramRun 及文件清单，
这些检查依赖同一时段的全局停写。出现运行未排空或目录变化时，维持停写并查清来源，再用新路径重做。
`runtime-backup.json` 是封存完成标记，记录共同停写窗口和文件 SHA-256。清单用于检测复制损坏，备份本身由受控存放和外部保留策略保护。

## 隔离恢复联合备份

先准备兼容的代码和执行环境、同 major 的隔离 PostgreSQL、独立 Redis、应用配置和外部 secret。先保持 Worker 与调度器停止。
恢复目录和目标数据库都必须是新建目标，应用使用的目录映射为 `<target-root>/{quant,results,artifacts,packages}`。

```bash
ARTIFACT_STORAGE_BACKEND=local CONFIRM_RESTORE=restore:wealth_os_runtime_recovery \
python3 scripts/ops/runtime_backup.py restore \
  --execution-environment-id "$execution_environment_id" \
  --postgres-container wealth-os-restore-postgres-1 --database wealth_os_runtime_recovery \
  --bundle /backups/wealth-os/runtime-20261125 --target-root /srv/wealth-os-runtime-recovery
```

恢复前验证四棵目录和 PostgreSQL 备份的完整性。恢复后保留 `postgres-restore.json` 和 `runtime-restore.json`，
后者的 `restored_awaiting_application_checks` 表示文件与数据库已恢复。通过以下检查完成应用验收：

1. 使用隔离配置启动 API，禁用运行派发。核对固定数据版本与快照、策略版本、制品引用、审计事件及授权，比较备份前的摘要和代表性数据。
2. 通过 `POST /api/v1/program-runs/{run_id}/restore-result` 和当前 `expected_version` 恢复样本投影；回读原制品和投影，确认再次修复返回 `reused`。如果需要模拟投影丢失，只在隔离演练数据上操作。
3. 通过部署指定的 secret provider 验证引用可解析。随后启用派发与同版本平台 Worker，复用冻结输入完成一条新运行，核对结果和资源回收。
4. 留存应用验收记录，演练结束后清理本次隔离资源。故障时保留原备份和目标日志，基于具体错误处理后使用新目标复验。

## 本地与 CI 演练

快速、无真实 Docker 数据的负向测试：

```bash
bash scripts/tests/test_postgres_backup_restore.sh
python3 -m unittest discover -s scripts/tests -p test_runtime_backup.py
```

完整隔离 Compose 演练：

```bash
./scripts/wealth-os-ci backup
```

完整演练会创建专用 project/volume、迁移合成数据库到 head、验证三类错误输入、连续恢复两次并
清理资源。可机读报告、manifest 和 receipt 在该次临时演练目录中产生；正式迁移应把对应证据复制
到受控、不可变的操作记录系统。

## 对象存储、配置与其它数据

- 本地联合备份的制品目录只支持 `local` 后端。MinIO/S3 使用独立、版本化的对象备份和恢复流程；
  `sync_minio.sh` 提供镜像同步。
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
