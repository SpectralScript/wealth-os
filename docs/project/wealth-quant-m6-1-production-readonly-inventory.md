# M6.1：生产只读盘点

状态：当前 development-only，生产盘点不适用；首次非开发部署前重新启用
最后核验：2026-08-18

## 当前决定

项目所有者已确认 WealthOS 从未部署 production/staging，目前只进行 development。证据记录
`WQM-DEC-GREENFIELD-001` 固定以下事实：

- deployed environments 只有 `development`；
- 没有 production/staging 数据库、对象存储或 writer；
- production inventory、production backup 和 production soak 对本轮迁移不适用；
- development SQLite 和本地对象继续 `KEEP`；
- 本次没有外部状态变化，也没有数据库或对象写入。

机器证据位于
[`evidence/m6-1/2026-08-18-greenfield-decision.json`](evidence/m6-1/2026-08-18-greenfield-decision.json)，
并由 [`evidence-manifest.json`](evidence/m6-1/evidence-manifest.json) 以 SHA-256 固定。状态为
`NOT_APPLICABLE_GREENFIELD`，不是伪造的 production `COMPLETE` 报告。

## 已交付且继续保留的工具

- PostgreSQL 强制只读采集器：catalog、精确行数、时间范围、孤儿和 writer 观察；
- S3/MinIO 只读采集器：受控前缀列举、有界回读、内容 hash 和引用核对；
- secret 脱敏、目标 fingerprint、JSON Schema、CLI 和 CI 门禁；
- 本机 `BLOCKED_NO_TARGET` preflight 原始证据，作为绿地决定前的环境事实保留。

这些工具没有删除，因为首次 staging/production 部署前仍是必需门禁。

## 环境约束

`NOT_APPLICABLE_GREENFIELD` 只能在 `APP_ENV=development` 使用。Settings 在 staging、production 或
其它环境看到该状态时必须拒绝启动。准备首次非开发部署时：

1. 将状态恢复为 `BLOCKED_NO_TARGET`；
2. 创建专用只读数据库与对象存储身份；
3. 执行未截断的 M6.1 采集并验证 Schema/hash；
4. 只有真实报告为 `COMPLETE` 后才进入该环境的 capability cutover；
5. 不得沿用本轮 greenfield decision 作为未来生产数据不存在的证据。

详细命令仍见[生产只读盘点手册](../operations/wealth-quant-migration-readonly-inventory.md)。
