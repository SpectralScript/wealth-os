# M6.18C：物理退役 WealthOS 旧 L1—L4 数据内核

状态：`COMPLETE`
日期：2026-08-20
适用工程：WealthOS

## 结论

WealthOS 内部第二套 L1—L4 数据内核已经物理删除。运行时不再包含
`app/domain/data`、`app/application/data`、`app/infrastructure/data`、旧 data consumer、
DataTask Worker runtime 或 data cutover 工具；对应专属测试、AKShare/TuShare fixture 和
`wealth_data` schema 建表/演进 migration 同步删除。

当前边界固定为：

```text
/data/sources -> SourceControlService -> QuantGateway.probe_source -> WealthQuant source adapter
/data/assets  -> WealthOS 产品目录投影 -> /quant/data/snapshots + /quant/data/read
              -> WealthQuant canonical Snapshot / bounded partition read
```

WealthOS 只保存来源配置、secret 引用、启停、健康投影、RBAC、业务运行和审计；L1—L4 payload、
DataContract、manifest、质量、lineage、Snapshot、partition 与 query receipt 只由 WealthQuant 持有。

## 物理删除范围

- 旧领域、应用、基础设施数据内核与 `application/data_consumers`；
- 旧 DataTask Worker runtime 与 `apps/api/scripts/data_cutover`；
- 49 个旧数据内核专属测试、两组来源 fixture，及后续暴露的 4 个 cutover 专属测试；
- 0093—0111、0113—0115、0117—0124 中共 30 个 `wealth_data` 建表/演进 migration；
- WealthOS 对 DuckDB 的直接依赖；
- 3 个没有 WealthQuant Snapshot/有界读取契约的旧 live 标准项，以及后端 schema、OpenAPI、Web 类型、
  UI 分支和测试夹具中的 live 兼容语义。

live 项不是改回直连来源：`live_cn_a_quotes`、`live_cn_etf_quotes`、`live_cn_index_quotes` 已从产品目录
退役。若未来恢复，必须先在 WealthQuant 建立公开 DataContract、Snapshot/质量语义和有界读取契约，
然后由现有 QuantGateway 投影；禁止恢复平台内 provider proxy。

## 保留的绿地迁移链

M6.18C 没有删除 WealthOS 平台业务迁移。为保证空库可重建，迁移链收敛为：

```text
20260724_0092
  -> 20260730_0112  旧 public 数据表不可逆清理
  -> 20260809_0116  WorkflowRun 平台运行对象
  -> 20260818_0125  旧量化 ORM 不可逆清理
  -> 20260819_0126  独立来源控制面
```

0112 继续负责删除 0092 以前的旧 public 数据表；0125 继续负责删除 19 张旧量化 ORM 表并清理
`position_lots` 的旧量化 lineage 列。全新 SQLite 迁移回归确认 head 不创建任何旧 data platform 表，
同时保留 Workflow 与来源控制面表。

## Development 空库实证

2026-08-20 使用唯一安全入口重新创建 `wealth-os-development` 的 `wealth_quant` 数据库，并从空库
执行当前迁移链。运行结果为：

- Alembic：`20260819_0126 (head)`；
- 0112 与 0125 显式列出的 53 个退役表名，跨全部非系统 schema 残留数：`0`；
- `wealth_data` / `data_platform` 旧 schema 残留数：`0`；
- `source_control_connections`、`source_control_health_observations`、
  `source_control_audit_events` 保留数：`3`。

应用服务在重建和实表核验期间保持停止；核验完成后已通过 development `up --wait` 恢复，API/Web
健康检查通过，Data/Research Worker 均返回 `pong`。全过程没有删除 PostgreSQL volume，也没有触碰
test、staging 或 production。

## 门禁

`scripts/verify_wealth_os_m6_18c_legacy_data_retirement.py` 阻止：

- 旧目录、import、DataPlatformBase、DuckDB 直接依赖或 30 个 migration 回归；
- OpenAPI 恢复旧 assets/live/read/partitions 路由；
- 标准目录、API schema、生成类型、UI 或测试重新引入没有 WealthQuant Snapshot 契约的 live 项；
- 绿地迁移链断裂或 Quant Snapshot/有界读取入口缺失。

M6.18A/B/C/D 至此全部完成，M6.18 整体在 development 代码、空库迁移、测试与门禁范围内完成。
首次 staging/production 部署仍必须按 M6.1 重新盘点环境证据；本记录不冒充非开发部署验证。
