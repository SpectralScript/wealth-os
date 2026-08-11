# 数据模块最终验收报告

日期：2026-07-31
结论：**DM-61..DM-64 全部通过，工程制品恢复发布准入；DM-59 未授权、未执行**
验收依据：
[数据模块彻底重构实施蓝图](data-module-refactoring-plan.md)、
[数据模块分轮开发计划](data-module-development-plan.md)、
[G8 历史复核记录](data-module-g8-acceptance.md)

## 一、结论摘要

第三次验收已闭合 `DM-60` 发现的全部发布阻断项。当前目标制品可以从真实 HTTP
请求经 transactional outbox 和 Data Worker 执行 durable TaskRun DAG，并使用
production 数据面完成受控来源访问、不可变对象存储、固定 Snapshot 查询和受审导出；
14 项数据平台指标、统一结构化日志、Dashboard 与十类告警也已进入正式装配。

旧 DataHub、旧数据项/数据产品、旧 route、ORM、task、CLI、前端页面、数据库表及
兼容 facade 已清除。新系统不读取旧表，不提供 fallback、dual-read 或 dual-write。

“恢复发布准入”只表示代码、迁移、制品和 production-equivalent 证据满足进入发布
流程的条件，不表示已经切换真实 production。本轮没有获得目标环境、制品版本和维护
窗口授权，因此没有执行 `DM-59`，也没有修改真实 production 数据。

## 二、G9 验收矩阵

| 阶段 | 结果 | 交付与证据 |
| --- | --- | --- |
| `DM-61` 执行闭环 | 通过 | outbox publisher、五种 `RunTarget` 的幂等 DAG、dispatcher、全部任务 handler、依赖激活、重试与 Run/Partition 终态聚合已装配；真实 HTTP 创建的 Run 经 outbox/Worker 完成，同一 Run 首次失败后原地恢复 |
| `DM-62` 生产数据面 | 通过 | S3 raw/canonical/manifest/export、locator/cache、Vault KV v2 resolver、production registry/runtime 与 Source probe 已装配；真实 MinIO 重复运行验证不可覆盖、hash、查询、导出与幂等 |
| `DM-63` 可观测性 | 通过 | 14 项低基数指标、JSON 结构化日志、API `/metrics`、Worker metrics server、Prometheus、Grafana Dashboard 和十类告警已落地；敏感/高基数标签由负向门禁约束 |
| `DM-64` 第三次验收 | 通过 | 独立 PostgreSQL、隔离对象存储、API/SDK/Agent、13 资产正式 research 基线、四类消费者、完整回归、构建、Prometheus 与 headed Chrome 验收全部通过 |

## 三、执行与数据面证据

### 3.1 durable 执行

- `end_to_end`、`extract_only`、`materialize_only`、`check_only` 和
  `publish_existing` 均从同一编译器生成确定性 DAG。
- Task 只在依赖成功后就绪；Worker 通过 application command 领取、开始、心跳、
  完成和失败，不直接控制 ORM 事务。
- durable commit 边界后的重试复用原 DataRun、TaskRun 和分区事实，不重复创建运行。
- 无依赖或多分区运行均能从持久化任务事实汇总到正确终态；outbox 具有领取、发布、
  重试和受控失败状态。
- API 集成测试实际执行 `POST /api/v1/data/runs -> outbox -> dispatcher -> GET Run`，
  不是在测试中绕过运行入口直接调用各数据内核。

### 3.2 production 数据面

- raw、canonical Parquet、Snapshot manifest 和 export 都写入 S3 兼容不可变对象；
  canonical locator 只从固定 manifest 解析对象，并使用有界本地缓存。
- production query/export 与 Worker 读取同一不可变对象事实；production 不回退
  development/local 路径，也不返回“运行时未配置”的 503 占位。
- Source 凭证只保存 `vault://` 引用，Worker 通过 Vault KV v2 在执行边界临时解析；
  DTO、API、日志和审计均不暴露 secret。
- TuShare、AKShare 和受控文件 Connector，以及 transform/check registry 都从封存
  production 组合根建立；Source health 使用正式 probe gateway。
- 隔离 MinIO 实例完成首次写入与重复执行，验证已存在对象的 size/hash 一致时幂等，
  内容漂移时失败关闭。

### 3.3 发布与消费

- 13 个正式 DataAsset 均具有冻结 definition、contract、policy、research Snapshot
  与正式 Release 基线，并通过固定 Snapshot 查询验证。
- 研究、风险、绩效和交易四类消费者继续只依赖新平台 query/fitness/gate 端口；
  API、Python SDK 和 Agent 使用同一 QueryReceipt 身份与 result hash。
- production channel 仍受实时 FitnessEvaluation、admin 权限、原因和危险确认门禁；
  本次验收没有把 research Release 冒充 production Release。

## 四、可观测性证据

正式指标集合为：

```text
data_plan_fire_delay_seconds
data_run_duration_seconds
data_partition_count
data_source_request_total
data_source_request_latency_seconds
data_source_quota_remaining
data_raw_bytes_total
data_transform_rows_total
data_quality_check_total
data_release_lag_seconds
data_asset_freshness_seconds
data_snapshot_query_duration_seconds
data_snapshot_query_rows
data_projection_drift_total
```

Prometheus 从 API `/metrics` 和 Worker metrics server 抓取，不再把健康检查 JSON 当作
指标。十类告警覆盖 freshness、automation、source auth/schema、quality、outbox、
lease、hash、watermark 和 release conflict；`promtool` 配置检查和规则故障注入全部
通过。日志字段由集中 schema 控制，不以 symbol、user ID、run ID 或 secret 作为
指标标签。

## 五、第三次验收中发现并修正的问题

1. Alembic `20260730_0112` 在 PostgreSQL `search_path` 下可能把旧
   `dataset_snapshots` 与目标 schema 同名表混淆。迁移现对旧对象显式使用 `public`
   schema，并先删除引用旧表的 lineage/raw 事实再删除旧 job/snapshot。
2. PostgreSQL 合约测试曾共享可逆性不同的 schema 状态。测试现为每个
   `test_postgresql_*` 用例创建独立数据库并在结束后强制回收，消除顺序依赖。
3. Compose test image 未包含 Prometheus/Grafana 制品。test stage 现复制监控配置，
   权威一键验收会验证这些文件。
4. G2 历史断言仍假定无依赖计划任务停留在 `planning`。断言已按 durable 终态聚合
   语义修正为 `succeeded`。

## 六、最终验证

| 门禁 | 结果 |
| --- | --- |
| 权威一键验收 `./scripts/wealth-quant test verify` | 通过；容器内后端、SDK、Web、CLI、Compose 全部通过并完成清理 |
| 后端完整 pytest、Ruff、strict mypy | 通过；mypy 覆盖 362 个应用源文件 |
| PostgreSQL 合约与迁移 | 18 项通过；空库直升、`0112` 终局迁移、迁移竞争和 lease 接管通过 |
| SDK | 10 项 pytest、Ruff、strict mypy 通过 |
| Web | ESLint、TypeScript、53 个 Vitest 文件共 289 项和 Next.js production build 通过 |
| S3 production-equivalent | 真实 MinIO 的存储、runtime 与 catalog 组合 10 项通过 |
| 可观测性 | 3 项专项、Prometheus config 和十类 rules 故障注入通过 |
| 图形化验收 | headed Google Chrome 覆盖七个数据工作区、空状态、受控动作、键盘焦点和 `390×844`；有效页面控制台零错误且无页面级横向溢出 |
| 文本门禁 | OpenAPI/route/task/bundle 旧入口扫描与 `git diff --check` 通过 |

图形化验收创建的 development 测试用户已停用，登录会话已撤销；用户记录与审计日志
按不可变审计要求保留。

## 七、发布边界与剩余现场条件

以下事项不是本轮代码缺口，但必须在真实 production 发布时现场确认：

- 真实 Vault、S3、TLS、网络策略、监控采集和告警通知通道；
- production 专属凭证、key ceremony、数据库备份、对象恢复点和冻结 manifest；
- 指定制品 digest、维护窗口、批准角色、停止线和整体回滚路径；
- 切换后的 API、Worker、Scheduler、Web、消费者和告警观察期。

这些操作统一属于 `DM-59`。只有用户对具体 production 环境、制品版本、维护窗口和
操作范围作出新的明确授权后才能执行；本报告和本轮实现均不构成该授权。
