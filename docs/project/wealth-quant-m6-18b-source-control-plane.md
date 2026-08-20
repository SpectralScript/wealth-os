# M6.18B：拆分并保留 WealthOS 来源控制面

状态：`COMPLETE`
日期：2026-08-19
适用工程：WealthOS

## 结论

WealthOS 的外部来源控制产品面已经从旧 L1—L4 数据平台实现中拆出。平台继续负责“谁可以使用哪个
来源”的治理事实；来源连接测试委托 WealthQuant，L1—L4 的“如何调用来源并形成数据”也归
WealthQuant。FastAPI 来源路由与健康 Worker 不再装配 WealthOS 的 Connector registry、SourceStream
探针或 `wealth_data` UOW。

```text
/data/sources
  -> SourceControlService
  -> source_control_connections / health_observations / audit_events
  -> QuantGateway.probe_source
  -> WealthQuant public source adapters

WealthQuant source adapters
  -> external provider
  -> L1 -> L2 -> PIT/L3 -> L4 -> manifest / Parquet / quality
```

## 保留与迁出的边界

| WealthOS 保留 | WealthQuant 独占 |
| --- | --- |
| connector capability 的平台投影 | connector/client/transport 与连接探测实现 |
| credential reference 与加密 secret | 请求协议、分页、重试、限流与 schema 解析 |
| 环境、启停、健康检查周期、quota/compliance policy | SourceStream、来源选择和抽取执行 |
| 最近健康状态与检查观察 | Raw/L1/L2/L3/L4、分区、Snapshot、manifest、quality |
| RBAC、配置审计与 API/UI | standalone Python 数据全流程 |

控制面表位于普通 `Base.metadata`：

- `source_control_connections`
- `source_control_health_observations`
- `source_control_audit_events`

它们不属于 `wealth_data` schema，也不引用旧 `SourceConnectorModel`、`StreamDefinitionModel`、
`SourceStreamModel`、物化、质量或来源选择表。凭证值不进入数据库、日志、DTO、错误详情或
`QuantSourceProbeRequest.__repr__`。

## API、Worker 与迁移

- `/api/v1/data/source-connectors*` 与 `/api/v1/data/sources*` 使用独立
  `SourceControlService`；标准资产目录在 M6.18C 后只保留 WealthQuant Snapshot 产品投影。
- 连接器目录来自 WealthQuant compatibility capability，并只在 WealthOS 添加产品展示元数据。
- 连接测试通过唯一 `QuantGateway.probe_source` 调用 WealthQuant 的 AKShare/TuShare 公共 adapter；
  返回只形成健康投影，不写 L1/L2 payload。
- 定时任务重命名为 `wealth_os.source_control.check_source_health`，明确这是平台控制任务，不冒充
  WealthQuant 数据任务。
- Alembic `20260819_0126` 新建控制面表。当前仅有 development 环境且已决定不兼容旧体系，因此
  不复制旧开发表数据；重新配置来源即可建立新事实。

## 门禁与后续

`scripts/verify_wealth_os_m6_18b_source_control_plane.py` 阻止来源路由和健康 Worker 组合根重新导入旧探针、
DataPlatform UOW 或 connector registry，并验证新模型、Gateway、Worker、迁移和文档。

本阶段当时保留的旧 `wealth_data` 模型、repository、迁移历史及 live standard-data 调用链，已在
[M6.18C](wealth-quant-m6-18c-legacy-data-retirement.md) 物理删除。无 WealthQuant Snapshot/有界读取
契约的 live 项已退役，未扩成通用来源代理；M6.18 现已整体完成。
