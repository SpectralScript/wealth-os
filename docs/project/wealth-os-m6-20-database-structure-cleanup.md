# M6.20：清理 WealthOS 数据库结构

状态：`COMPLETE`
日期：2026-08-20
适用工程：WealthOS

## 结论

当前 development PostgreSQL 与 SQLAlchemy `Base.metadata` 已达到零结构漂移。审计没有发现当前 ORM
之外的额外表或额外列；M6.18C 已清除的 L1—L4/量化表与旧 schema 仍保持不存在。本阶段只处理可由
Alembic、ORM 和 PostgreSQL catalog 共同证明的索引/约束问题，不提前删除仍有业务迁移前置条件的表。

## 清除范围

`20260820_0127_database_structure_cleanup.py` 清除了 12 个结构对象：

- 9 个与唯一约束使用完全相同列集合的普通重复索引；
- `orders.broker_last_event_at` 的旧索引；
- 已退出当前 ORM 的 `uq_orders_broker_external_id`；
- `workflow_runs.run_number` 同时拥有唯一约束和唯一索引时多余的唯一约束。

同时删除了 ORM 中 `AuditLog.id` 对主键重复声明的唯一约束元数据，并补齐 10 个已由当前 ORM 声明、
但历史 migration 未创建的索引：InstrumentTradingStatus 1 个、PositionLot 6 个、
TargetPositionFactorExposure 1 个、TradeLotAllocation 1 个、WeeklyReview 1 个。

所有主键、外键、业务唯一约束和检查约束均保留。Workflow、Broker、Order、Portfolio、Review 等业务表
没有被整表删除；其后续退役仍必须满足事实迁移、核验和恢复证据前置条件。

## 绿地与现有库路径

- 现有 development 库已验证 `20260819_0126 -> 20260820_0127` 原位升级；
- 0042 不再为绿地库创建已失效的订单约束/索引；
- 0116 不再同时创建 run number 唯一约束和唯一索引；
- SQLite 空库直升和 0092→head 回归均验证最终 revision 为 `20260820_0127`；
- 0127 对索引和约束采用精确名称及存在性检查，不使用名称前缀或模糊删除。

## PostgreSQL 验收

2026-08-20 先验证现有 development 库从 0126 原位升级，再按已批准的清除计划执行
`./scripts/wealth-os development reset-database --confirm-development-database-reset`，从空库完整重放
迁移链。重建后的 PostgreSQL 运行时验收结果：

```text
head=20260820_0127
removed_objects=0
required_indexes=10
exact_duplicate_index_groups=0
retired_tables=0
retired_schemas=0
source_control_tables=3
alembic check: No new upgrade operations detected.
```

0127 migration 本身不删除业务表或业务行，只删除上文列明的 12 个结构对象并补齐 10 个索引。
最终绿地验证按用户授权不可恢复地 drop/create 了精确目标
`project=wealth-os-development / service=postgres / database=wealth_quant`，因此原 development
业务数据已经归零；若没有操作前的外部备份，不能由本命令恢复。操作没有删除 PostgreSQL volume、
代码、备份目录或其它数据库，也没有触碰 test、staging、production。验证结束后 API、Web、
PostgreSQL、Redis、两个 worker 与两个 scheduler 均已恢复运行；API/Web 健康检查通过，两个 worker
均返回 `pong`。

## 持续门禁

`scripts/verify_wealth_os_m6_20_database_structure_cleanup.py` 固定 0127 revision、12 个清除对象、
10 个所需索引、ORM 负向标记和迁移测试断言；`tests/test_migrations.py` 从空库和 0092 两条路径验证
最终索引集合。首次非开发部署前仍须在目标环境执行只读盘点、备份/恢复演练、迁移和
`alembic check`，本记录不冒充非开发验证。
