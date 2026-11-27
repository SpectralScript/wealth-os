# 数据平台运行手册

类型：运行手册
状态：维护中
最后核验：2026-08-18
适用范围：WealthOS 来源控制面、标准目录，以及 WealthQuant L1—L4 平台接入

## 当前运行模型

M6.12 后，L1—L4 的 payload、DataContract identity、Snapshot manifest、Parquet、质量、PIT 与
lineage 只有 WealthQuant 可以写。WealthOS 保存外部来源配置、secret 引用、启停、连接测试、健康
投影、标准数据产品目录、权限、JobRun、审计和业务对象引用。

```text
本地 Python
  -> wealth_quant.open_quant
  -> L1 / L2 / L3 / L4 + manifest + Parquet

WealthOS Web / API
  -> QuantGateway
  -> 同一 WealthQuant runtime
  -> 只读 Snapshot/分区，或由 Quant Worker 执行结构化构建任务

WealthOS Data Worker
  -> 仅检查外部来源健康
```

禁止恢复旧 WealthOS L1/L2 writer、长期 dual-write 或在 WealthQuant 失败时静默 fallback。历史表与
对象尚未获删除授权，只能只读保留。

## 运行入口

| 用途 | 入口 |
| --- | --- |
| 标准数据产品目录 | `GET /api/v1/data/standard-items` |
| 数据源配置与健康 | `/data/sources`、`/api/v1/data/sources`、`/api/v1/data/source-connectors` |
| 实时不落库数据 | `POST /api/v1/data/standard-items/{item_code}/live` |
| L1—L4 Snapshot 目录 | `GET /api/v1/quant/data/snapshots` |
| 有界分区读取 | `POST /api/v1/quant/data/read` |
| 结构化构建任务 | `POST /api/v1/quant/jobs`，`job_type=quant_data_build` |
| 独立本地运行 | `wealth_quant.QuantConfig`、`wealth_quant.open_quant` |

以下入口已删除，出现调用即视为未迁移客户端：

- `POST /api/v1/data/standard-items/{item_code}/read`
- `GET /api/v1/data/standard-items/{item_code}/partitions`
- Data Worker 的 task drain、outbox、automation、retry 和 lease recovery 任务
- 数据平台 CLI 的 automation/retry/reclaim 命令

## 配置与存储

- 管理员可在「数据管理 → 数据源」选择 AKShare，配置名称、使用环境、连接超时和检查间隔。AKShare 使用公开接口，保存配置后可单独启用。
  依赖状态与在线接入状态分别在页面显示，定期检查在相应能力接通后生效。
- API 与 Quant Worker 的 `WEALTH_QUANT_RUNTIME_ROOT` 必须指向同一持久、可写、非根目录；默认容器值为
  `/var/lib/wealthquant/runtime`。
- 本地 Python 可以使用独立绝对目录，不需要启动 FastAPI、PostgreSQL、Redis 或 Celery。
- M6.17 后 development 无需权威开关或能力清单；数据构建与读取只能经 QuantGateway 调用
  WealthQuant，契约或运行时不满足时失败关闭。
- source secret 只能由 WealthOS 的受控 resolver 注入，禁止进入 manifest、日志、任务 payload 或 Web
  响应。
- runtime root 与平台 artifact root 是不同边界；不要把 `/var/lib/wealthquant/artifacts` 当作 L1—L4
  manifest catalog。

## 构建 L1—L4

优先在独立 Python 工程直接导入 WealthQuant。平台需要触发时，只提交结构化 `quant_data_build`，由
Quant Worker 经唯一 QuantGateway 执行。任务必须具备幂等键、明确资源上限和可验证 checkpoint；完成
checkpoint 至少保存 snapshot ID、manifest hash、contract hash 与 disposition。

L1 只能由 source producer 生成且没有上游；L2 必须由 transform producer 生成并冻结 L1 Snapshot 与
分区引用；L3/L4 只能引用契约允许的直接上游。任何不满足层级、质量或 lineage 不变量的 manifest 必须
在 WealthQuant 内失败，平台不得修补后写入。

## 读取与排障

先调用 Snapshot catalog，固定 `layer + asset_key + snapshot_id`。行读取必须再提交完整 DataContract、
一个或多个明确 partition keys、最大行数，以及可选的 effective/known/ingested 时间上界。不要根据
WealthOS 目录中的日期字段猜测 PIT 时间语义。

常见情况：

- 目录为空：确认本地构建与平台使用同一个 runtime root，并核对 `layer` 和 `asset_key`。
- `503 quant_authority_blocked`：检查 development authority 清单、兼容 manifest 与决策证据。
- Snapshot 可见但读取失败：核对 DataContract version/hash、partition keys 和 manifest 的对象 hash；
  禁止改用旧 API 重物化。
- quality 为 `fail`：只允许 quarantine；不能通过平台改写为 canonical。
- source disabled：已有 Snapshot 仍可读；新 L1 获取必须先由平台管理员启用固定来源，不自动换源。
- manifest/object 不一致：停止消费并保留现场，使用 WealthQuant 完整性检查定位；禁止覆盖对象或手工改
  manifest。

## Worker 与监控

- Quant Worker：执行 `wealth_os.quant.execute`，负责 L1—L4 构建和其它结构化量化长任务。
- Data Worker：只注册 `wealth_os.source_control.check_source_health`，经 QuantGateway 调用 WealthQuant
  来源 adapter，并维护 WealthOS 来源健康投影。
- Data Beat：只定期调度来源健康；若出现旧 execute/publish/automation/retry/reclaim 任务，应立即停止
  Worker 并运行 M6.12 policy gate。
- 日志只记录受控的 job/snapshot/asset 关联字段，不记录 secret、原始凭证或整行 payload。

## 备份、清理与非开发环境

M6.12 不授权删表、删除对象、缩短保留期或清理 Alembic 历史。development 的旧数据只读保留；清理
必须依据精确 inventory、备份回读、引用扫描、保留期和用户对目标的单独授权。

当前项目从未部署 staging/production，`NOT_APPLICABLE_GREENFIELD` 只对 development 有效。首次非开发
部署前必须重新执行 M6.1 强制只读盘点，形成目标环境 writer/reader/表/对象证据，并另行批准切换、
回滚和清理。不得把本地决定直接提升到 staging/production。

## 产品安全边界

- WealthOS 永久不提供券商写接口或自动下单。
- Snapshot 的 canonical disposition 只表示数据质量准入，不授予任何券商连接、订单提交或自动执行能力。
- **生产级数据准入阻断**：首次非开发部署前，未完成目标环境 M6.1 盘点、质量/PIT/lineage 核验、
  备份回读与独立批准时，不得启用 L1—L4 构建或把 Snapshot 用于生产级消费者。

## 验证

```bash
python3 scripts/verify_wealth_os_m6_12_data_fact_cutover.py
./scripts/wealth-os-ci policy
./scripts/wealth-os-ci api
./scripts/wealth-os-ci web
```

实现决定与回滚边界见[M6.12 迁移记录](../project/wealth-quant-m6-12-l1-l4-data-fact-cutover.md)。
