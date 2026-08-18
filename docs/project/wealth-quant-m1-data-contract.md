# WealthQuant M1 数据契约兼容边界

类型：跨工程迁移契约
状态：L1—L4 共用 DataContract/Snapshot v1 已冻结
最后核验：2026-08-15
权威实现：`../wealth-quant/src/wealth_quant/data`

## 结论

WealthQuant 已独立实现 `wealth-quant.data-contract/v1` 与
`wealth-quant.snapshot-manifest/v1`，并用完全合成的 L1/L2 黄金样本固定 canonical hash、UTC
半开时间范围、自然分区、producer、质量和直接 lineage。WealthOS 当前代码是迁移来源，不再是这些公共契约的 owner。

本文件只冻结跨工程边界，不让 WealthOS 立即依赖或切换 WealthQuant，也不授权真实数据迁移、
停止 writer、删除旧表、对象或代码。接入仍必须经过唯一 `QuantGateway`。

## 概念映射

| WealthQuant v1 | WealthOS 当前来源概念 | 迁移约束 |
| --- | --- | --- |
| `ContentHash` | `app.domain.data.canonical.ContentHash` | 机器格式统一为 `sha256:<64 hex>`；由 adapter 显式转换 |
| `AssetKey` | `app.domain.data.identifiers.AssetKey` | 保持小写 `snake_case`；禁止 ORM UUID 进入公共键 |
| `ContractVersion` | 同名 value object | 正整数语义对齐；WQ 契约 hash 是独立身份 |
| `TimeRange`、`PartitionKey`、`DataScope` | `app.domain.data.scope` 同名类型 | UTC、`[start,end)`、最多三维自然分区对齐 |
| `DataLayer` | `app.domain.data.assets.DataLayer` | `source_replica`、`standard`、`derived`、`application_dataset` 机器值对齐 |
| `DerivedDefinition`、`DerivedDAG` | 当前 Universe/Feature/Label 定义与运行 | 纯定义和拓扑归 WQ；平台 Task、权限和采用记录不进入 DAG |
| `DatasetDefinition`、`TemporalSplitPolicy` | 当前 DatasetSnapshot、前视审计和训练/回测配置 | WQ manifest 固定输入、列、权重、切分和泄漏结果；平台只存稳定引用 |
| `SnapshotManifest` | `DatasetSnapshot` 与 L1/L2 分区/读取快照的组合概念 | 不是 ORM 或 DTO 的逐字段复制；按 WQ manifest 重建 |
| `SnapshotRef` | 当前 snapshot/release/lineage 引用 | 只传技术身份，不传用户、权限、Task 或 `ProgramRun` |

WealthOS 的 `StandardDataSnapshot` 是当前查询读取范围的快照语义，不能直接冒充 WealthQuant 的
不可变 manifest；`DatasetSnapshot` 中的平台 UUID、状态机、审计和 release 投影也不能进入 WQ
公共 API。后续 adapter 应从已提交的 WQ manifest 构造平台 read projection。

## M1 兼容门禁

- WealthQuant 可在不启动 WealthOS/FastAPI 的环境中导入、构造、序列化和回读契约。
- L1 只能由 source producer 产生且无上游；L2 只能由 transform producer 产生，并冻结直接 L1
  Snapshot 和分区对象身份。
- Python 与未来 `QuantGateway` 对同一 manifest 必须得到相同 contract/manifest/object hash。
- WealthOS 不复制 WQ dataclass，不从 WQ 内部模块导入，也不把 HTTP DTO 作为跨工程契约。
- WQ Schema major 不兼容时 adapter 必须拒绝并给出平台错误映射，不能静默降级。

权威字段、不变量、固定 hash 和生成命令见兄弟工程
`../wealth-quant/docs/architecture/l1-l2-snapshot-contract.md`。本地 Parquet + manifest、manifest catalog、有界分区读取、M2 合成 L1→L2→固定 PIT→QueryReceipt，以及 M3 历史 PIT→L3→L4→泄漏门禁闭环已经在 WealthQuant 完成。下一迁移切片是 WealthOS QuantGateway 契约和首批真实来源 adapter；当前实现仍不代表多进程 writer、远端对象、跨工程查询等价或生产切换已完成。
