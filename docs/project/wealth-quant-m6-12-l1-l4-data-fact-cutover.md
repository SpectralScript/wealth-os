# M6.12：L1—L4 数据事实切换

类型：已实施迁移记录
状态：完成（development 权威切换）
最后核验：2026-08-18
决定：`WA-M6.12-DATA-FACT-001`

## 结果

M6.12 将 development 中 L1—L4 的技术事实单向切到独立 WealthQuant。自本切片起，Snapshot
manifest、Parquet 对象、DataContract identity、质量、PIT/lineage 与直接上游引用只有 WealthQuant
可以创建。WealthOS 不再拥有可达的 L1/L2 物化 writer，也不在 WealthQuant 失败时回退旧实现。

本阶段没有删除数据库表、对象、Alembic 历史或 development 数据。旧内部实现仅作为尚未授权删除的
历史迁移来源保留，已从 FastAPI、Web、Beat、Data Worker 和运维 CLI 断开；它们不再是运行事实源。

## 权威边界

| 事实或能力 | 唯一 owner / 入口 | WealthOS 保留职责 |
| --- | --- | --- |
| L1 来源副本、L2 标准数据、L3 派生数据、L4 应用数据集 | `wealth_quant.data` | 保存平台任务引用和展示投影 |
| Snapshot manifest、分区对象、质量、lineage、PIT 时间语义 | WealthQuant runtime root | 通过 QuantGateway 只读投影 |
| L1—L4 构建 | 本地 `wealth_quant` 或 `quant_data_build` / Quant Worker | 鉴权、幂等 JobRun、取消、审计和错误映射 |
| 有界读取 | `quant.data.read` 或 `/api/v1/quant/data/read` | 鉴权、DTO 和资源上限 |
| 外部来源配置、secret、启停、连接测试、健康投影 | WealthOS | 平台唯一业务事实，继续保留 |
| 标准数据目录、字段说明与来源绑定 | WealthOS 只读产品目录 | 不复制 L1—L4 payload 或 manifest |
| 实时不落库查询 | `/api/v1/data/standard-items/{item_code}/live` | 仍是平台来源控制面能力，不形成 L1—L4 事实 |

## 已关闭的旧入口

- 删除 `POST /api/v1/data/standard-items/{item_code}/read`。
- 删除 `GET /api/v1/data/standard-items/{item_code}/partitions`。
- Web 删除 `readStandardData`、`listStandardDataPartitions` 和旧物化/刷新表单。
- Data Worker/Beat 删除旧 task drain、outbox publish、automation、retry release 与 lease reclaim；只保留来源健康检查。
- 数据平台 CLI 删除旧自动化、重试与租约恢复命令；只保留 `check-source-health`。

旧 URL 不提供兼容写入或隐式 fallback。调用方必须显式迁移到 `/api/v1/quant/data/*` 或独立
`wealth_quant` 公共包。

## 新读取投影

`GET /api/v1/quant/data/snapshots` 现在除了 Snapshot identity、质量、处置、时间和行数，还返回：

- Snapshot 总字节数与直接上游 Snapshot IDs；
- 每个分区的稳定 partition key；
- object/schema hash 与行数、字节数；
- effective/known 有界时间范围；
- 分区级冻结上游 Snapshot IDs。

这些字段直接投影 WealthQuant manifest，不在 WealthOS 重算或另存一份权威副本。

## 契约约束

WealthQuant 有界行读取必须由调用方提供完整 `DataContract`，并显式选择 Snapshot 和 partition keys。
旧 WealthOS 标准目录的日期字段不能被猜测为 `effective_at / known_at / ingested_at`；因此 M6.12 不建立
自动跨契约转换，也不恢复“选择日期后自动物化并读取”的旧接口。未来如需 Web 行预览，应先建立
内容寻址、版本化的 DataContract registry，再只把精确契约引用传给 QuantGateway。

## 验证与回滚

- `scripts/verify_wealth_os_m6_12_data_fact_cutover.py` 阻止旧 API、Web client、Worker/Beat/CLI writer 回流。
- OpenAPI/TypeScript 契约、Gateway Parquet 闭环测试、Web Snapshot 状态测试和全局 policy 必须通过。
- 回滚只允许回滚平台 adapter/展示；禁止重新启用旧 writer 或双写。需要恢复旧数据时只读访问保留的
  历史对象和数据库备份，并另行审批迁移。
- 当前决定仅适用于 development。首次 staging/production 部署前仍须重新执行 M6.1 只读盘点和独立
  cutover 审批，不能沿用 `NOT_APPLICABLE_GREENFIELD`。
