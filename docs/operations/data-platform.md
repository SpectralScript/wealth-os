# 数据平台运行手册

类型：运行手册
状态：维护中
最后核验：2026-07-31
适用范围：DataAsset、Source、AutomationPolicy、DataRun、质量、Snapshot/Release、查询与排障

本手册只描述 G8 目标数据平台。旧 DataHub、数据项、数据产品、兼容热投影和旧任务
入口已从运行时删除，不得按历史路径恢复。生产原子切换必须遵守
[G8 切换运行手册](../project/data-module-g8-cutover-runbook.md)并取得独立授权。

## 运行模型

```text
Source + SourceStream
  -> AutomationPolicy / 手工 Run
  -> DataRun / TaskRun / ExecutionAttempt
  -> RawObject / ExtractionEvent
  -> CanonicalPartition / AssetMaterialization
  -> AssetCheckResult / QualityIssue
  -> DatasetSnapshot
  -> AssetRelease
  -> API / Python SDK / Agent / 业务消费者
```

稳定用户语义是 `DataAsset`，来源差异由 `SourceSelectionPolicy` 和
`MaterializationDefinition` 承接。消费者必须固定具体 Snapshot/Release，并保存
QueryReceipt；不得直接访问 provider、热表或当前 Release head。

## 前置条件

- 数据库已升级到 Alembic head `20260730_0112`。
- 对象存储、签名密钥、Redis、Data Worker 与 Scheduler 健康。
- production 使用 S3 兼容对象存储和 Vault KV v2；Source 凭证只以 vault 引用配置，
  API 与日志不得回显 secret，production 不得回退本地路径。
- production 发布前已生成适用的数据库备份和对象存储恢复点。
- 真实交易保持关闭，除非另有独立交易授权。

优先使用项目统一脚本：

```bash
./scripts/wealth-quant <environment> migrate
./scripts/wealth-quant <environment> up
./scripts/wealth-quant <environment> status
```

## 前端入口

- `/data`：数据平台总览。
- `/data/assets`：DataAsset 目录、契约、物化、来源政策与健康。
- `/data/sources`：Source、Stream、凭证配置状态、健康与额度。
- `/data/automations`：AutomationPolicy。
- `/data/runs`：DataRun、Task、Partition、Attempt 与恢复动作。
- `/data/quality`：检查结果与 QualityIssue 处置。
- `/data/snapshots`：Snapshot、FitnessEvaluation 与 Release。
- `/data/access`：有界查询、QueryReceipt、导出与 lineage。

旧 `/data/items`、`/data/products`、`/data/legacy/*` 和 `/market-data` 不再存在。

## 日常操作

### 配置来源

1. 在“数据 → 来源”创建 Source，并选择受控 Connector。
2. 绑定允许的 Stream，提交非敏感配置和 write-only vault 凭证引用。
3. 执行健康探测；确认 schema hash、权限、额度和启用状态。
4. 在资产详情核对 SourceSelectionPolicy。来源角色只属于具体资产政策，不能全局化。

### 运行与恢复

手工、立即、定时、周期和发布触发都生成同一 `DataRun`。API 只创建任务，不在请求
内抓取数据。运行详情必须能看到：

- 冻结的资产、契约、物化、来源和质量政策 revision；
- Task、Partition、Attempt、lease、重试和 checkpoint；
- RawObject、ExtractionEvent、CanonicalPartition 和物化结果；
- 检查结果、QualityIssue、Snapshot、Release 与 lineage。

失败时仅使用服务端返回的 `allowed_actions` 执行取消、重跑或恢复。不得手工修改
Run 状态、推进 watermark、覆盖 raw/canonical 对象或复活过期 lease。

Data Worker 通过 outbox 和 dispatcher 领取 ready TaskRun。五种 `RunTarget` 使用同一
持久化 DAG 编译器；故障恢复必须复用原 Run/TaskRun，由 lease 与 retry policy 决定
后续动作。若 Run 长时间停留在非终态，依次检查 pending outbox、依赖状态、ready
任务、Attempt lease 和 Worker metrics，不能另建 Run 掩盖原故障。

### 质量与发布

1. 先检查追加式 AssetCheckResult。
2. QualityIssue 的 acknowledge、resolve 或 waive 不能改写原始检查证据。
3. waive 必须受用途、批准人、期限和职责分离约束。
4. 候选 Snapshot 先按目标用途生成 FitnessEvaluation。
5. production 发布只允许 admin，要求实时 `allowed` 评估、原因和独立危险确认。
6. Release head 通过 generation 与 lock version 原子推进；冲突必须重新读取。

### 查询与消费

- API 使用 `/api/v1/data/query`、`/api/v1/data/exports` 和
  `/api/v1/data/lineage`。
- Python 使用独立 `wealth_quant_data` SDK。
- 查询必须提供 typed selector、scope、decision time、semantics、fields 和有界预算。
- 导出由服务端重新执行正式查询，只返回 opaque artifact ref 与 hash。
- 前端、Agent 和策略不能提交任意 SQL、对象路径或凭证。
- 研究使用 research Release；交易使用 production Release 并逐输入重算 Fitness。

## 监控与告警

- API 暴露 `/metrics`；Data Worker 在配置的独立端口暴露 metrics，不使用 `/health`
  代替 Prometheus endpoint。
- Grafana 的 Data Platform Dashboard 展示自动化延迟、Run 时长、分区、来源请求与
  额度、raw bytes、transform rows、质量检查、发布延迟、资产新鲜度、Snapshot 查询
  和 projection drift。
- 告警覆盖 freshness、automation、source auth/schema、quality、outbox、lease、
  hash、watermark 和 release conflict。发布前运行：

```bash
promtool check config infra/prometheus/prometheus.yml
promtool test rules infra/prometheus/tests/data-platform-alerts.test.yml
```

- 指标标签禁止使用 symbol、user ID、run ID、对象 key 或 secret。结构化日志可携带
  受控执行关联字段，但必须经过集中脱敏，禁止记录上游凭证和原始错误正文。

## 排障顺序

1. **目录不可用**：检查 active Contract、MaterializationDefinition、
   SourceSelectionPolicy、QualityPolicyVersion 与 CatalogRevision。
2. **来源失败**：检查 Source/Stream 健康、凭证配置状态、schema hash、额度与重试分类。
3. **Run 排队**：检查 Redis、Scheduler、Data Worker、outbox 与队列。
4. **Attempt 失败**：检查冻结 revision、lease、checkpoint、RawObject hash 和错误分类。
5. **物化失败**：检查 schema preflight、三时态、分区范围、输入 manifest 和资源上限。
6. **质量阻断**：处理具体 QualityIssue；不得跳过检查或修改结果。
7. **查询失败**：检查 Snapshot/Release 覆盖、manifest、对象 hash、用途和预算。
8. **交易阻断**：逐个 production 输入重算 Fitness，不得回退 research 或旧表。

## 备份、恢复与对象清理

- 数据库恢复按[备份与恢复](backup-recovery.md)执行，默认先恢复到隔离实例验证。
- G8 最终数据库迁移不可 downgrade；回滚只能恢复完整数据库备份与旧应用制品。
- 对象清理只接受带 SHA-256、byte size、`reference_count=0` 和核验证据的精确 key。
- 禁止 glob、前缀扫描、宽目录递归删除或边检查边删除。
- 所有候选对象必须先完整预检；任一对象变化时本批次零删除。

发布准入见[发布验收](release-validation.md)，当前成熟度与外部环境缺口见
[当前状态](../project/status.md)。
