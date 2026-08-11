# WealthOS PostgreSQL 备份恢复基线

类型：工程与运维验证基线
状态：已完成
最后核验：2026-08-12
权威范围：P00-G04-T05 的数据库快照、不可变清单、隔离恢复、失败语义和本地/CI 演练证据

## 结论

PostgreSQL 备份已从可覆盖的压缩 plain SQL 升级为 custom dump 与同目录不可变
manifest。恢复脚本在任何数据库写入前验证文件大小、SHA-256、TOC 条目与 fingerprint，
默认只创建不存在的新数据库，并要求 `CONFIRM_RESTORE=restore:<target>` 精确确认。成功后还会
核验表数量和 Alembic revision，再生成不可覆盖的 verified receipt。

2026-08-12 已在独立 Compose project 中把空数据库升级到 Alembic head
`20260809_0116`，写入 3 行确定性合成数据，生成约 885 KB custom dump，并从同一份备份连续
恢复两个隔离数据库。两个目标的 migration revision、用户表数量、合成行数与内容 MD5 均与源库
一致。演练没有连接、覆盖或读取 production 数据。

## 覆盖与边界

| 对象 | T05 覆盖 | 恢复验证 | 明确边界 |
| --- | --- | --- | --- |
| PostgreSQL schema | custom dump 的 schema、约束、索引、序列、函数及库内 extension 对象 | TOC 条目数/fingerprint、用户表数量、`pg_restore --exit-on-error` | cluster role、tablespace 和库外 extension package 不在备份内 |
| PostgreSQL data | 所有 dump 可见表数据与 sequence state | 合成表 3 行、稳定内容 MD5、重复恢复 | 大型生产数据的逐表业务 hash 由具体迁移另行定义 |
| 迁移元数据 | `alembic_version`、PostgreSQL server version、数据库大小和表数量 | revision 精确一致；默认要求相同 PostgreSQL major | manifest 只登记 revision，不包含对应 Git 源码或镜像 |
| 权限 | 文件和目录按 `umask 077`，dump/manifest/receipt 为 `0600`；dump 使用 `--no-owner --no-privileges` | 快速测试检查权限 | 角色、grant、secret 和身份系统必须由部署配置另行恢复 |
| 对象存储/制品 | 只登记边界 | 无 | MinIO/S3、local artifact volume 不在 PostgreSQL dump 中，不能以本演练宣称已恢复 |
| 配置与运行状态 | 只登记边界 | 无 | env file、secret、Redis、Docker volume、CI secret 不进入备份 |
| ClickHouse | 不覆盖 | 无 | 当前主运行栈未启用；旧脚本不构成可恢复证据 |

## 不可变 manifest 契约

`scripts/ops/postgres_backup_manifest.py` 采用严格字段集合和 `schema_version=1`。manifest
记录备份文件名/大小/SHA-256、UTC 创建时间、源库和用户、PostgreSQL version/major、Alembic
revision、库大小、用户表数量、TOC 条目数/fingerprint，以及 retention class。未知字段、缺字段、
符号链接、跨目录文件、大小或 checksum 漂移都会失败。

允许的 retention class 为 `migration-baseline`、`daily`、`weekly`、`monthly` 和
`legal-hold`。本基线不自动删除任何备份；manifest 固定
`deletion=external-explicit-only`，真正的保留时长、WORM/异地复制和销毁批准由目标环境的外部
备份系统负责。脚本用 exclusive create 拒绝覆盖已有 dump、manifest、receipt 或演练报告。

## 恢复保护与失败语义

1. dry run 不读取备份、不写数据库，只展示精确目标和前置条件。
2. 非 dry run 必须提供 manifest、精确确认值和新目标数据库名；`postgres`、`template0`、
   `template1` 默认受保护，目标也不得与源数据库相同。
3. checksum、TOC fingerprint、PostgreSQL major 和目标不存在检查均在 `createdb` 前完成；
   major 升级只有经过独立演练并显式设置 `ALLOW_POSTGRES_MAJOR_UPGRADE=1` 才允许继续。
4. `pg_restore` 或恢复后核验失败时，只删除本次脚本刚创建的精确隔离目标；已有数据库永不 drop、
   永不覆盖，原备份与 manifest 永不修改。
5. 成功 receipt 固定 source/target、manifest hash、backup hash、目标 server version、Alembic
   revision、表数量和 `verified` 状态。失败恢复不得生成 verified receipt。

生产恢复不是自动操作。任何指向 staging/production 的高影响操作仍需对精确环境、目标库、备份
manifest、代码版本和维护窗口单独授权。

## 演练与负向证据

快速脚本测试使用受控 fake Docker 覆盖：成功备份、权限、拒绝覆盖、缺确认、损坏文件、源库误用、
PostgreSQL major 不兼容、已有目标、同备份两次恢复，以及部分恢复失败后的精确清理。

真实 Docker 演练使用独立 project `wealth-os-t05-backup-rehearsal` 和独立 volume，执行：

- Alembic 空库到 head；
- 三行含正数、负数和定点小数的合成数据；
- custom dump、manifest 自校验与 TOC 校验；
- 损坏副本、源库目标和已有目标三类 fail-closed 门禁；
- 同一备份到两个全新目标的连续恢复；
- revision、用户表数、行数和内容 hash 一致性；
- receipt 与可机读 rehearsal report；
- 成功/失败后的隔离数据库、容器、网络和 volume 清理。

CI 新增 `./scripts/wealth-os-ci backup`，由周度/手工 `backup-rehearsal` 扩展 job 在原生
linux/amd64 执行，15 分钟超时，cold/warm 预算为 900/480 秒；快速负向测试同时进入每次变更的
`policy` 门禁。

## 回滚点

- 数据恢复的回滚点始终是原始 dump、manifest 和恢复前未被修改的源数据库。
- 隔离演练失败时清除且只清除本次新建目标；修复原因后换用新目标名重试，禁止复用部分恢复库。
- migration 切换必须把本 manifest/receipt 作为证据附在切换记录中；应用回滚还需使用 manifest
  中 Alembic revision 对应的 Git 代码/镜像，不能只回滚数据库。
- T05 没有建立 production 自动清理、对象存储恢复、配置恢复或备份 UI；这些仍由 P07-G02 完成。

详细操作命令见[备份与恢复手册](../operations/backup-recovery.md)，CI 责任见
[最小 CI 与耗时基线](wealth-os-ci-baseline.md)。
