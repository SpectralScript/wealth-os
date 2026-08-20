# M6.19：开发数据库归零

类型：已实施迁移记录
状态：已完成
最后核验：2026-08-20
决定：`WA-M6.19-DEV-DB-RESET-001`

## 目标与边界

M6.19 清空 development PostgreSQL 中的全部业务数据，并从空数据库执行当前 Alembic migration，
用于消除迁移期间积累的开发记录。精确目标固定为：

- Compose project：`wealth-os-development`；
- Compose service：`postgres`；
- PostgreSQL database：`wealth_quant`；
- 环境文件：`.env.development`，且 `APP_ENV=development`。

本操作不适用于 test、staging 或 production；不删除 PostgreSQL volume，不触碰 Redis、
`wealth_quant_runtime_data`、`artifact_data`、源码、Git 历史或远端服务。它也不代表 M6.18 已实施：
在 M6.18 旧 L1—L4 源码/ORM 物理清理完成前，当前 Alembic head 仍可能创建相应的空历史表。

## 安全入口

唯一入口是：

```bash
./scripts/wealth-os development reset-database \
  --confirm-development-database-reset
```

命令按以下顺序执行：

1. 校验 `APP_ENV=development`、Compose project 后缀和显式确认参数；
2. 校验 `POSTGRES_DB` / `POSTGRES_USER` 是安全 identifier，并拒绝
   `postgres`、`template0`、`template1`；
3. 停止 API 与 Worker 数据库调用方，只启动 development PostgreSQL；
4. 读取容器的 `com.docker.compose.project` 与 `com.docker.compose.service` 标签，必须精确匹配；
5. 终止目标数据库连接，只 drop/create `wealth_quant`；
6. 执行 `alembic upgrade head` 和 `alembic current --check-heads`；
7. 保持应用服务停止，避免验证结束后自动写入新业务数据。

此操作不创建备份。development 数据被明确视为可丢弃数据，执行后不能从该命令恢复；如需保留某次
开发样本，必须在执行前通过独立备份流程导出。

## 持续门禁

- `scripts/verify_wealth_os_m6_19_development_database_reset.py` 检查环境限制、确认参数、容器标签、
  受保护数据库、精确 drop/create 和 Alembic 重建步骤；
- `scripts/tests/test_wealth_os_cli.sh` 使用隔离 fake Docker 验证拒绝路径和调用顺序；
- 全局 policy 禁止把归零实现改成 `down --volumes`、`docker volume rm` 或目录递归删除。

本机执行完成后，应记录 Alembic head、空库检查和容器目标；不得把未运行 Docker runtime 的静态
门禁冒充为数据库已经归零。

## 2026-08-19 本机执行记录

Docker Desktop 已通过正常启动恢复 daemon，未强制终止进程，也未删除任何 volume。正式入口随后
核验容器标签为 `project=wealth-os-development`、`service=postgres`，目标数据库为 `wealth_quant`，
完成精确 `dropdb` / `createdb`，并迁移至 Alembic `20260819_0126 (head)`。

首次执行在 `dropdb` 前发现 `psql -c` 不展开 `:'target_database'`，数据库未被修改。入口已改为在
`validate_postgres_identifier` 校验后使用已验证数据库名生成连接终止 SQL，并增加 CLI 回归断言；
静态 M6.19 门禁与 CLI 测试均通过。

运行时验收结果：

- 32 个旧数据模块表和 19 个旧量化 ORM 表，共 51 个退役旧表，跨 `public` / `data_platform`
  查询的残留数为 `0`；
- `position_lots` 中 `strategy_id`、`strategy_version_id`、`strategy_run_id`、`strategy_code`、
  `strategy_version` 五个退役列的残留数为 `0`；
- 当前非系统 schema 共 129 个表；排除唯一 migration 账本 `alembic_version` 后，精确查询得到非空
  业务表数量为 `0`；
- PostgreSQL 健康，API、Data Worker/Scheduler、Research Worker/Scheduler 均保持停止；迁移过程中
  启动的 Redis 保持健康，但没有应用调用方写入数据库。

上述运行记录发生在 M6.18C 之前，当时“旧表不存在”只指由 `20260730_0112` 和 `20260818_0125`
明确退役的 51 个表。后续 M6.18C 已另行物理删除剩余空 L1—L4 源码、表定义与 migration；M6.19 的
数据库归零仍不能替代 M6.18C 的代码与迁移门禁证据。

## 2026-08-20 M6.18C 后复验

M6.18C 重写绿地迁移链后再次运行同一安全入口，数据库从 0092 直接执行 0112，再执行
0116、0125、0126，并最终停在 `20260819_0126 (head)`。对 0112/0125 当前显式列出的 53 个退役
表名做跨非系统 schema 查询，残留数为 `0`；`wealth_data` / `data_platform` schema 残留数为 `0`；
三张独立来源控制面表保留数为 `3`。重建和实表核验期间应用服务保持停止；随后为恢复 WealthOS
可运行性执行 development `up --wait`，API/Web 健康，Data/Research Worker 均返回 `pong`。未删除
volume，未触碰非 development 环境。

## 2026-08-20 M6.20 后复验

M6.20 新增结构清理 revision 后，再次通过同一安全入口归零精确 development 数据库并从首个 migration
完整重放至 `20260820_0127 (head)`。运行时核验确认 12 个清理对象残留为 `0`、10 个当前 ORM 必需
索引全部存在、精确重复索引组为 `0`、53 个退役表和旧 schema 残留为 `0`，三张来源控制面表完整
保留。归零未删除 volume，也未触碰 test/staging/production；随后恢复全部 development 服务，
API/Web 健康且 Data/Research Worker 均返回 `pong`。
