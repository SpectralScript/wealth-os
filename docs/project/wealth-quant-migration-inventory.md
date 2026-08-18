# WealthQuant M0 迁移台账

类型：源码冻结、事实归属与迁移处置台账
状态：已建立；M6.11 旧 Python 研究与回测链收口完成，首次非开发部署门禁已冻结
台账 ID：`WQM0-20260815-01`
来源基线：WealthOS `3d916cd2da864e04305f1fd982afe71d93d99fa2` 加 2026-08-15 当前工作区变更
最后核验：2026-08-18
权威范围：WealthOS 已实现数据/量化能力迁往 WealthQuant 时的源码、事实、入口、配置、测试、处置、顺序与回滚

## 结论

M0 已把当前迁移对象登记为可审计台账，但没有迁移代码、数据库或对象。当前工作区不是干净提交，因此 Git revision 只作为共同祖先；本台账和校验器以当前文件系统为准。任何命中本台账范围的源码变化，都必须在合并前重新核对对应台账行。

迁移后的唯一依赖方向是 `wealth-os -> wealth-quant`。L1—L4、量化运行、技术制品、回测和纯数值计算的目标技术 owner 是 WealthQuant；WealthOS 只保存来源 secret 引用、用户/权限、Task/ProgramRun、业务关联、采用决定、真实组合事实和可重建投影。

本台账不授权读取生产 secret、移动真实数据、启停 writer、删表、删除对象或删除源码。上述动作必须在对应迁移批次中单独完成只读盘点、备份回读、预演和批准。

## 字段与状态

| 字段 | 允许值或含义 |
| --- | --- |
| 处置 | `MOVE` 原能力迁入；`REWRITE` 保留意图但解除平台耦合；`KEEP` 留在 WealthOS；`DELETE_AFTER_CUTOVER` 仅在切换验收后删除；`DROP` 已废弃且不迁移 |
| 当前状态 | `BASELINED` 已盘点；`NEEDS_MEASURE` 需只读测量；`NEEDS_FIXTURE` 需提取合成黄金样本；`PARTIAL` 已完成目标的一部分但仍有明确缺口；`FROZEN` 已在 WealthQuant 固定契约与样本身份；`BLOCKED` 在决策或授权前不能切换 |
| owner | `WealthQuant`、`WealthOS` 或按行明确拆分；不能用共同 owner 规避唯一 writer |
| reader/writer | 当前可达入口，不表示目标架构允许继续存在 |

同一能力可以拆成 `MOVE/REWRITE` 和 `KEEP` 两个结果，但同一事实、表或对象前缀在任一时刻只能有一个正式 writer。对比期只允许新路径 shadow read。

## 源码能力台账

| 台账 ID | 当前源码 | 当前能力 | 当前 reader / writer | 目标 owner 与处置 | 目标位置 | 黄金样本与回滚 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WQM-CAP-001 | `apps/api/app/domain/data/**/*.py` | 数据标识、契约、范围、L1—L4 层级、质量、lineage、Snapshot、Release、运行与状态机 | application/data 读写；API、Worker、研究、回测和 SDK 读取 | WealthQuant；`MOVE` 纯契约，`REWRITE` 平台运行/审计语义 | `wealth_quant.data.contracts`、`wealth_quant.data.domain` | 候选：value object、state machine、snapshot/release kernel 测试；旧模块保留到 adapter 切换 | BASELINED |
| WQM-CAP-002 | `apps/api/app/application/data/**/*.py` | 来源、规划、物化、质量、发布、查询、导出、自动化和 L1/L2 runtime | data API/Worker 写；SDK、研究、回测、风险读 | WealthQuant；核心 `REWRITE`；权限、平台 Task/ProgramRun `KEEP` | `wealth_quant.data` facade/application；WealthOS `QuantGateway` | 候选：G1—G3、R01、materialization、query、coverage 测试；按用例逐个回切 | BASELINED |
| WQM-CAP-003 | `apps/api/app/infrastructure/data/**/*.py` | PostgreSQL 元数据、Parquet、DuckDB、local/S3 object、connector、repository 和 composition root | application/data 与 Worker 写；query/API 读 | WealthQuant；adapter `REWRITE`；WealthOS 权限投影 `KEEP` | `wealth_quant.adapters.data`、`wealth_quant.data.storage` | 候选：repository、S3、canonical、production runtime 测试；旧 backend 保持只读回滚 | BASELINED |
| WQM-CAP-004 | `apps/api/app/infrastructure/data/connectors/**/*.py`，`apps/api/app/infrastructure/data/*source*.py`，`apps/api/app/infrastructure/data/catalogs/*.json` | AKShare、Tushare、受控 JSON、来源能力目录和探测 | 数据 runtime 调用；来源页面/API 管理 | WealthQuant；source adapter `MOVE/REWRITE`；secret 管理 `KEEP` | `wealth_quant.adapters.sources` | 候选：connector fixture 与 schema/rate-limit/permission 测试；原 connector 可回切 | BASELINED |
| WQM-CAP-005 | `packages/wealth_quant_data/src/wealth_quant_data/**/*.py` | 旧进程内/HTTP 标准数据 client 与兼容契约已移出代码工程 | 无运行时 reader/writer；旧源码仅在仓库外 M6 可恢复备份 | WealthQuant 公共 API 已替代；旧包完成 `DELETE_AFTER_CUTOVER` 与 `DROP` | `wealth_quant.data`、版本化 WQ wheel | QuantGateway/架构测试已替代旧 client 测试；备份位于代码根外 `.migration-backups/m6-retired-public-python` | BASELINED |
| WQM-CAP-006 | `apps/api/app/backtesting/**/*.py` | 旧 Python runner、事件回测、vectorbt 扫描与验证已在 M6.11 删除 | 无 reader/writer；历史 BacktestRun 由 service 只读 | WealthQuant 已接管；旧实现完成 `MOVE/REWRITE` 后 `DROP` | `wealth_quant.backtest` | WQ 黄金样本与 QuantGateway 回归已替代；旧源码不得恢复 | BASELINED |
| WQM-CAP-007 | `apps/api/app/research/**/*.py` | 旧 Qlib converter/workflow 已在 M6.9/M6.11 删除 | 无运行时 reader/writer；历史 ResearchRun 由 service 只读 | WealthQuant 已接管；旧实现完成 `REWRITE` 后 `DROP` | `wealth_quant.adapters.qlib`、`wealth_quant.experiment` | WQ Qlib 契约与 Worker 测试已替代；旧运行器不得恢复 | BASELINED |
| WQM-CAP-008 | `apps/api/app/risk/**/*.py` | 风险引擎、协方差、历史模拟、前瞻情景、因子模型和优化 | risk service/API 写；组合、研究与页面读 | WealthQuant；纯数值 `MOVE`；业务风险处置 `KEEP` | `wealth_quant.portfolio`、`wealth_quant.risk` | 候选：covariance、historical simulation、factor risk、optimizer；旧计算器作数值回归 | BASELINED |
| WQM-CAP-009 | `apps/api/app/services/backtests.py`，`apps/api/app/services/external_factor_artifacts.py`，`apps/api/app/services/factor_model_releases.py`，`apps/api/app/services/research_quality.py`，`apps/api/app/services/research_runs.py`，`apps/api/app/services/run_artifacts.py`，`apps/api/app/services/strategy_health_alerts.py`，`apps/api/app/services/strategy_lifecycle.py`，`apps/api/app/services/strategy_promotions.py`，`apps/api/app/services/strategy_signals.py` | 已删除的历史回测/研究、模型发布、制品与策略治理 service | 无 reader/writer | 技术事实已由 WealthQuant `REWRITE`，旧 service 完成 `DROP` | WQ experiment/models/backtest；WOS application/quant | QuantGateway、Worker 和物理缺失门禁替代旧 service | BASELINED |
| WQM-CAP-010 | `apps/api/app/services/brinson_attribution.py`，`apps/api/app/services/factor_exposures.py`，`apps/api/app/services/factor_performance_attribution.py`，`apps/api/app/services/industry_lookthrough.py`，`apps/api/app/services/portfolio_optimizations.py`，`apps/api/app/services/risk_analytics.py`，`apps/api/app/services/transaction_costs.py`，`apps/api/app/services/xirr.py` | 归因、暴露、穿透、费用与收益率业务解释；旧优化/风险 service 已删除 | 业务解释由平台读写；旧优化/风险无 reader/writer | 纯数值 WealthQuant `MOVE/REWRITE`；旧优化/风险 `DROP`；真实组合账本和业务解释 WealthOS `KEEP` | `wealth_quant.portfolio`、`wealth_quant.risk` | WQ optimizer/risk 测试与平台 Gateway 风险收据替代旧数值 oracle | BASELINED |
| WQM-CAP-011 | `apps/api/app/models/backtest.py`，`apps/api/app/models/research.py`，`apps/api/app/models/strategy.py`，`apps/api/app/models/optimization.py` | 已删除的 Backtest、ResearchRun/Artifact、Strategy/Factor、Optimization ORM | 无 reader/writer | 技术事实已迁往 WealthQuant `REWRITE`；开发环境旧 ORM 完成 `DROP` | WQ manifest/metadata repository；WOS 稳定引用 | 空表检查、不可逆 migration 与源码物理缺失共同门禁 | BASELINED |
| WQM-CAP-012 | `apps/api/app/models/market.py`，`apps/api/app/models/policy.py`，`apps/api/app/models/portfolio.py`，`apps/api/app/models/review.py` | 市场参考、风险预算/快照、组合/持仓、绩效/复盘混合事实 | 多个 service/API 写；全平台读 | 市场/PIT 输入和纯计算由 WealthQuant `REWRITE`；真实 Portfolio/Ledger/Decision/Review 由 WealthOS `KEEP` | WQ data/risk inputs；WOS 业务聚合 | 必须按 ORM 类拆分，不允许整表搬迁；旧表是业务回滚来源 | NEEDS_MEASURE |
| WQM-CAP-013 | `apps/api/app/api/v1/data_platform.py`，`apps/api/app/api/v1/backtests.py`，`apps/api/app/api/v1/research_runs.py`，`apps/api/app/api/v1/strategies.py`，`apps/api/app/api/v1/portfolio_optimizations.py`，`apps/api/app/api/v1/risk.py`，`apps/api/app/api/v1/risk_budgets.py`，`apps/api/app/schemas/data_platform/**/*.py`，`apps/api/app/schemas/backtest.py`，`apps/api/app/schemas/research.py`，`apps/api/app/schemas/strategy.py`，`apps/api/app/schemas/risk.py` | HTTP 鉴权、平台 DTO 与 QuantGateway 端点；旧量化端点/Schema 已删除 | Web/外部 client 只调用现行平台 API | WealthOS `KEEP/REWRITE`；旧量化 router/schema `DROP`；不得迁入 WealthQuant | WOS router → use case → QuantGateway | OpenAPI、API error、鉴权与旧路径缺失测试 | BASELINED |
| WQM-CAP-014 | `apps/api/app/workers/data/**/*.py`，`apps/api/app/workers/data_platform_tasks.py`，`apps/api/app/workers/quant_tasks.py`，`apps/api/app/cli/data_platform.py`，`apps/api/app/cli/wealth_quant_migration_inventory.py`，`apps/api/app/cli/wealth_quant_retirement.py` | 数据与原生量化长任务、恢复、CLI、M6.1 强制只读盘点和 M6.5 退役计划 | Celery/运维命令写；inventory/retirement plan 只读 | 量化执行用例 WealthQuant `REWRITE`；Celery、ProgramRun、平台调度和迁移/退役门禁 WealthOS `KEEP` | WQ CLI/facade；WOS Quant Worker adapter/运维 CLI | Worker 幂等、取消、恢复和 CLI 退出码测试；M6.11 禁止旧 task 恢复，M6.13 已删除旧 StrategyRun/Signal CLI | BASELINED |
| WQM-CAP-015 | `apps/web/src/app/(main)/data/**/*.tsx`，`apps/web/src/app/(main)/quant/**/*.tsx`，`apps/web/src/features/data-platform/**/*.tsx`，`apps/web/src/features/quant/**/*.tsx` | 外部数据源、标准数据、量化项目/实验/模型/制品 UI | 调用 WealthOS API；无直接 writer | WealthOS `KEEP/REWRITE`；`DROP` 已删除旧数据工作流页面 | WealthOS Web | 页面状态与 API contract 测试；已有结果可读是降级回滚 | BASELINED |
| WQM-CAP-016 | `apps/api/app/core/config.py`，`compose*.yml`，`infra/docker/*.Dockerfile`，`infra/grafana/dashboards/data-platform.json`，`infra/grafana/dashboards/wealth-quant-overview.json` | 数据/研究/制品配置、运行装配和观测 | API/Worker/运维读取 | WQ runtime 配置 `REWRITE`；部署 secret、队列、平台观测 WealthOS `KEEP` | 两边独立 settings 与兼容预检 | Compose/config/架构测试；保留版本化旧镜像与配置清单 | BASELINED |
| WQM-CAP-017 | `apps/api/alembic/versions/20260515_0006_strategy_signals.py`，`apps/api/alembic/versions/20260515_0007_backtesting.py`，`apps/api/alembic/versions/20260718_0020_research_runs.py`，`apps/api/alembic/versions/20260718_0021_run_artifacts.py`，`apps/api/alembic/versions/20260719_0058_factor_model_v2.py`，`apps/api/alembic/versions/20260719_0059_factor_model_releases.py`，`apps/api/alembic/versions/20260719_0068_portfolio_optimization_runs.py`，`apps/api/alembic/versions/20260728_0093_data_platform_schema.py`，`apps/api/alembic/versions/20260729_*.py`，`apps/api/alembic/versions/20260730_011*.py`，`apps/api/alembic/versions/20260731_0113_source_health_schedule.py`，`apps/api/alembic/versions/202608*_standard*.py`，`apps/api/alembic/versions/20260814_0120_fixed_natural_partitions.py`，`apps/api/alembic/versions/20260814_0121_exact_coverage_identity.py`，`apps/api/alembic/versions/20260814_0123_single_source_per_connector.py`，`apps/api/alembic/versions/20260814_0124_fixed_connector_configuration.py` | 量化与数据表演进历史 | Alembic 写，应用 ORM 读写 | WealthOS 历史 `KEEP`；目标 Schema 由 WealthQuant 自己管理；旧表 `DELETE_AFTER_CUTOVER` | WQ 独立 metadata migration/version | migration 测试与备份恢复；禁止把 WOS migration 复制成 WQ migration | BASELINED |

## 数据库与对象存储台账

生产行数、字节数、最早/最晚时间、NULL/孤儿和对象实存量尚未读取，统一标记 `NEEDS_MEASURE`。该状态会阻断数据切换，但不阻断 Q01 的契约和合成样本开发。

| 台账 ID | 当前事实/载荷 | 当前 owner、reader、writer | 目标归属与处置 | 数据量 | 核对与回滚 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| WQM-DATA-001 | `data_platform.source_connectors`、`stream_definitions`、`data_sources`、`source_streams`、`source_health_checks`、`data_assets`、`data_contracts`、`materialization_definitions`、`materialization_inputs`、`source_selection_policies`、`source_selection_policy_entries`、质量政策/结果/问题表 | data commands 写；API/UI 读 | 定义、能力和质量事实迁入 WQ；secret 引用、启停、用户审计和平台投影留 WOS；`REWRITE` | 未测 | schema/row/hash/引用核对；WOS 旧表只读回切 | NEEDS_MEASURE |
| WQM-DATA-002 | `data_platform.data_runs`、source bindings、outbox、run partitions、task runs、attempts、watermarks、quota、automation | data Worker/commands 写；运行/API/观测读 | QuantRun/数据运行事实进 WQ；ProgramRun/平台编排进 WOS；`REWRITE` | 未测 | 先关联后切换，队列 drain；禁止状态机逐字段复制 | NEEDS_MEASURE |
| WQM-DATA-003 | `raw_objects`、`extraction_events`、`asset_materializations`、`canonical_partitions`、L1/L2 coverage、write intents、`source_replica_partitions`、`standard_data_partitions`、`standard_data_snapshots` | materialization/runtime 唯一写；query/SDK 读 | L1/L2 metadata 与载荷由 WQ `MOVE/REWRITE`；旧表切换后删除或归档 | 未测 | schema、行数、内容 hash、PIT、coverage、lineage、代表查询和恢复 | NEEDS_MEASURE |
| WQM-DATA-004 | `dataset_snapshots`、`asset_releases`、`asset_release_heads`、`lineage_events`、`data_query_receipts`、`catalog_revisions`、控制/来源配置审计 | release/query/catalog commands 写；全平台按引用读 | Snapshot/Release/lineage/query receipt 技术事实 WQ `MOVE`；平台审计投影 WOS `KEEP` | 未测 | artifact identity 与签名兼容；旧 reader 可回切 | NEEDS_MEASURE |
| WQM-DATA-005 | `markets`、`exchanges`、`instruments`、identifier/classification、corporate actions、trading status、calendar/session/rule | market services 写；研究、回测、组合、风险读 | WQ 持有量化 PIT 数据和 Snapshot；WOS 持稳定业务引用/展示投影；`REWRITE` | 未测 | 业务键、双时间、公司行动和历史 Universe 黄金样本 | NEEDS_MEASURE |
| WQM-DATA-006 | `backtest_runs`、`backtest_equity_points`、`backtest_trades`、`backtest_reports`、`research_runs`、`run_artifacts`、`factor_model_releases`、strategy/factor/run/signal/health/promotion、`portfolio_optimization_runs` | quant services/API/Worker 写；研究/量化 UI 读 | 技术事实迁入 WQ；采用、告警和业务关联留 WOS；旧 ORM `DELETE_AFTER_CUTOVER` | 未测 | 合成导出、metric/ledger 容差、artifact hash、旧表备份回读 | NEEDS_MEASURE |
| WQM-DATA-007 | `risk_budgets`、`risk_snapshots`、`risk_rules`、`risk_check_results`、组合/持仓/账本/绩效/复盘表 | WOS 业务 service 写；量化/风险计算读 | 真实业务事实 WOS `KEEP`；只把固定 Snapshot 输入和纯计算结果契约交给 WQ | 未测 | 禁止整表搬迁；以稳定 input ref/result artifact 做跨工程对比 | NEEDS_MEASURE |
| WQM-DATA-008 | `.staging/**`、`raw/sha256/**`、`source_replica/partitions/sha256/**`、`standard/partitions/sha256/**`、`canonical/{layer}/{asset_key}/sha256/**`、`snapshots/standard/sha256/**`、`snapshots/manifests/sha256/**`、`exports/{snapshot_id}/{export_id}/**` | local/S3 data backend 唯一写；DuckDB/query/export 读 | WQ object backend `MOVE/REWRITE`；不得改变内容身份 | 未测 | 对象清单、size/hash、manifest 引用、孤儿/staging、隔离回读 | NEEDS_MEASURE |
| WQM-DATA-009 | `research/{owner_user_id}/{job_run_id}/{kind}.json.gz` 与 `research/{owner_user_id}/{job_run_id}/factor_exposures.json.gz` | run artifact service 写；研究/量化 UI 下载 | 技术 artifact 改为无平台 user 路径的 WQ content-addressed 制品；WOS 保存权限映射；`REWRITE` | 未测 | 旧 key 到 ArtifactRef 映射、gzip/hash/媒体类型回读 | NEEDS_MEASURE |
| WQM-DATA-010 | `/tmp/wealthquant-artifacts`、`/tmp/wealthquant-data-query-cache`、S3 bucket `wealthquant-artifacts` | API/Worker 本地或 S3 adapter | WealthQuant `REWRITE` 为显式 profile 与 fsspec/object backend；WealthOS 只注入配置引用 | 未测 | 路径边界、缓存可丢弃性、bucket inventory 和版本化恢复 | NEEDS_MEASURE |

## 配置、入口与消费者台账

| 台账 ID | 当前配置或入口 | 当前消费者 | 目标处置 | secret/安全边界 | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| WQM-SURF-001 | `DATA_OBJECT_PUBLIC_URI_PREFIX`、`DATA_QUERY_CACHE_ROOT`、`DATA_QUERY_RECEIPT_SIGNING_SECRET` | data composition/query | WQ 重命名并进入显式 profile；WOS adapter 只接收引用 | 签名 secret 不进 manifest/log | BASELINED |
| WQM-SURF-002 | `DATA_VAULT_URL`、`DATA_VAULT_TOKEN`、`DATA_SOURCE_CREDENTIAL_SECRET`、`TUSHARE_TOKEN`、`TUSHARE_BASE_URL` | source credential resolution/connectors | WQ standalone 支持本地 secret provider；WOS 继续管理平台 secret 并最小注入 | 不复制、不导出、不进入黄金样本 | BASELINED |
| WQM-SURF-003 | `ARTIFACT_STORAGE_BACKEND`、`ARTIFACT_LOCAL_ROOT`、`ARTIFACT_S3_*`、`ARTIFACT_DOWNLOAD_LIMIT_BYTES` | artifact storage/service | WQ artifact backend；WOS 保存权限与业务引用 | access key 只在运行时注入 | BASELINED |
| WQM-SURF-004 | `RESEARCH_JOB_*`、`CELERY_RESEARCH_QUEUE`、`CELERY_DATA_QUEUE`、`DATA_METRICS_PORT` | Quant Worker、scheduler、metrics | WQ 接收稳定结构化请求；Celery/队列/端口留 WOS；Sandbox 配置已删除 | webhook 与平台 secret 不传入 WQ | BASELINED |
| WQM-SURF-005 | `/api/v1/data/*` | Web、兼容 client | WOS API `REWRITE` 为 QuantGateway；只保留外部数据源与标准数据产品面 | 权限、错误映射、审计留 WOS | BASELINED |
| WQM-SURF-006 | backtest/research/strategy/optimization/risk API | Web、Worker、CLI | WOS API `REWRITE`；算法和 artifact 调用 WQ | 不向 WQ 传 JWT/ORM/user object | BASELINED |
| WQM-SURF-007 | data/research Celery tasks 与 data/qlib/strategy CLI | Scheduler、运维、开发者 | 长任务经 WOS Worker adapter；独立本地流程使用 WQ CLI | 稳定 JSON event/exit code；日志不是契约 | BASELINED |
| WQM-SURF-008 | `/data/sources`、`/data/assets`、`/quant/projects/**` | 用户 | 页面留 WOS；数据/量化结果改读 WQ reference/projection | WQ 不感知页面状态和用户权限 | BASELINED |
| WQM-SURF-009 | `wealth_os.open_wealth_os` 与 `wealth_quant_data` | 已无运行时消费者；历史调用方改用 WealthQuant 公共 API | `DELETE_AFTER_CUTOVER` 已完成；源码移至代码根外可恢复备份 | 不再发布平台 Python 功能层；WealthOS 只作为 Web 平台 | BASELINED |

## 测试与黄金样本台账

现有测试只是迁移候选证据。只有完全合成、去平台标识、固定时钟/随机种子并在 WealthQuant 独立运行后，才能标记为正式黄金样本。

| 台账 ID | 当前证据 | 迁移目标 | 等价性判据 | 当前状态 |
| --- | --- | --- | --- | --- |
| WQM-TEST-001 | `apps/api/tests/test_data_platform_value_objects.py`、`test_data_platform_state_machines.py`、`test_data_platform_snapshot_release_kernel.py`、`test_data_platform_lineage_receipts.py` | WQ `data-contract/v1`、`snapshot-manifest/v1` 与 `tests/fixtures/m1` | canonical JSON/hash、UTC `[start,end)`、L1/L2 lineage 与质量不变量固定 | FROZEN |
| WQM-TEST-002 | `apps/api/tests/test_data_platform_canonical_commit.py`、`test_data_platform_raw_ingestion.py`、`test_data_platform_s3_object_stores.py`、`test_data_platform_s3_integration.py` | Parquet/manifest/object backend | WQ 已实现本地 schema/row/byte/hash/manifest 门禁、fsspec 内容寻址、本地多进程锁和 S3 条件 manifest；真实 S3 workload identity、并发与故障注入仍待 staging | PARTIAL |
| WQM-TEST-003 | `apps/api/tests/test_r01_source_replica_foundation.py`、`test_r01_standard_data_foundation.py`、`test_standard_data_module.py`、`test_standalone_standard_data_runtime.py`、`test_r01_investment_dataset_foundation.py` | M2/M3 数据纵向切片 | WQ 已固定合成来源→L1→L2、固定/历史 PIT、QueryReceipt、动态 Universe、Feature/Label L3、三类上游 L4、时间切分、权重、幂等恢复、DAG 环拒绝和未来 Feature 发布前阻断；跨工程查询等价仍待 adapter 验证 | FROZEN |
| WQM-TEST-004 | `apps/api/tests/fixtures/data_platform/**/*.json`、connector/native source 测试 | AKShare/Tushare source adapter | WQ 已实现延迟加载 client、统一表格 adapter、空结果、限流/重试、secret 和 schema drift 合成测试；批准 endpoint 的许可合规 fixture/真实权限失败仍待提取 | PARTIAL |
| WQM-TEST-005 | `apps/api/tests/test_wealth_quant_gateway.py`、`apps/api/tests/test_wealth_quant_worker.py`、`apps/api/tests/test_m6_11_legacy_python_execution_retirement.py` | 研究/模型/Qlib/回测接入与旧链退役 | WQ 已实现显式 native Qlib executor、稳定 vectorbt 指标和回测公共契约；WOS 只验证 Gateway/Worker 接入并禁止旧策略运行时恢复 | FROZEN |
| WQM-TEST-006 | `apps/api/tests/test_covariance_risk.py`、`test_historical_simulation.py`、`test_factor_risk_model.py`、`test_portfolio_optimizer.py`、`test_wealth_quant_shadow_cutover.py` | 风险与组合计算、能力级 shadow/cutover | WQ 已真实运行 NumPy 线性因子风险和 CVXPY 最小方差 adapter；M6.4 已固定组合优化年化/日频单位、现金 identity、L2 gamma、数值容差、hash-only evidence 与 fail-closed 门禁，production 代表窗口仍待 M6.1 后采集 | PARTIAL |
| WQM-TEST-007 | `apps/api/tests/test_wealth_quant_gateway.py`、`apps/api/tests/test_python_package_architecture.py`、`apps/api/tests/test_wealth_quant_shadow_cutover.py`、`apps/api/tests/test_wealth_quant_retirement.py` | 独立 wheel、唯一 QuantGateway、逐能力切换与退役门禁 | WQ wheel 无 WealthOS/FastAPI；Gateway 等价、逐能力路由、hash-only evidence、retirement assessment、永久保留项和无通用 destructive CLI 已固定；旧公共包和专属测试已 `DROP` | FROZEN |

## 未决事项与阻断条件

当前六项均已冻结；“阻断范围”只在首次非开发部署或未来出现新外部状态时重新生效。

| 台账 ID | 未决事项 | 必须取得的证据 | 阻断范围 | owner | 当前状态 |
| --- | --- | --- | --- | --- | --- |
| WQM-DEC-001 | 用户确认从未部署 staging/production；PostgreSQL production inventory 当前不适用，development 数据保留 | `WQM-DEC-GREENFIELD-001` hash；首次非开发部署前再取得 production `COMPLETE` 报告 | 首次非开发数据库复制/切换前重新打开 | WealthOS 运维 | FROZEN |
| WQM-DEC-002 | 用户确认不存在 production bucket；S3/MinIO production inventory 当前不适用，development 对象保留 | `WQM-DEC-GREENFIELD-001` hash；首次非开发部署前执行未截断 inventory 和回读 | 首次非开发对象复制/清理前重新打开 | WealthOS 运维 | FROZEN |
| WQM-DEC-003 | WQ 本地 metadata 首版采用 manifest-only；Snapshot manifest 与内容寻址 QueryReceipt 为权威，数据库只可作可重建索引 | M2 合成闭环、幂等冲突、失败不发布与 receipt 回读测试 | 无；多进程索引和远端 adapter 另行设计 | WealthQuant | FROZEN |
| WQM-DEC-004 | WQ 已冻结旧 identity 只读 plan；当前没有 production 实存制品需要迁移，development 投影保留 | greenfield 决策与确定性 identity 测试 | 首次发现非开发旧制品时重新打开 | WealthQuant + WealthOS adapter | FROZEN |
| WQM-DEC-005 | WQ 已冻结 `SecretRef` 与 standalone provider；当前没有 production 身份或 secret 需要迁移 | greenfield 决策、脱敏和最小权限测试 | 首次非开发来源接入时重新打开 | 双工程各自 owner | FROZEN |
| WQM-DEC-006 | M6.5 边界重审完成：1 组 retired，9 组平台/开发事实 KEEP，0 删除候选 | machine manifest、greenfield hash、零阻断 CI 与只读 CLI | 无；未来出现精确孤儿目标时另建批次 | WealthOS | FROZEN |

## 迁移顺序与回滚锚点

1. `WQM-CAP-001` 的纯契约与 `WQM-TEST-001` 合成样本先进入 WealthQuant。
2. 以 `WQM-CAP-002/003/004` 建立一个合成来源的 L1→L2→Parquet→Snapshot→PIT query→QueryReceipt 闭环（M2 已完成）。
3. 继续以 `WQM-TEST-003` 建立历史 PIT→L3 Universe/Feature/Label→L4 Dataset→泄漏门禁闭环（M3 已完成）。
4. 以 `WQM-TEST-005` 建立 L4→Experiment/Run→Ridge/Qlib port→Artifact/Registry 闭环（M4 本地最小切片已完成）。
5. 以 `WQM-TEST-005/006` 建立 Signal/OrderIntent→事件回测/Ledger→Risk/Optimization→PaperPortfolio 闭环（M5 本地最小切片已完成）。
6. WealthOS 新建唯一 `QuantGateway`，先 fake、再真实 adapter；API/UI 不直接导入 WealthQuant 内部模块。
7. 使用 `wealth-os production inventory` 对 `WQM-DATA-001` 至 `010` 执行获批的强制只读测量；当前仅工具/本机阻断证据完成，production 报告待执行。
8. 保持旧 writer 唯一，按 capability 以 hash-only shadow 比较新结果；组合优化先导已接线但默认 legacy，只有 production inventory、样本 assessment 和审批全部通过后才可在维护窗口显式切换。
9. 每批回滚锚点是旧 wheel/镜像、旧 reader/writer 配置、数据库备份和对象清单；不合并新旧写入。
10. 只有跨工程契约、黄金样本、恢复和 reader 引用扫描通过后，才能执行 `DELETE_AFTER_CUTOVER`。

## M0 完成度

| 检查项 | 结论 |
| --- | --- |
| 源码、API、页面、Worker、CLI、配置和测试范围 | 已建立基线 |
| 当前 reader/writer 与目标 owner | 已按能力建立基线；具体函数调用图在各迁移批次复核 |
| 数据库表族和对象前缀 | 已登记代码侧事实 |
| 生产数据量和活跃 writer | 未测；阻断真实数据切换；M6.1 工具已就绪但当前无 production 目标/只读凭据 |
| 黄金样本 | L1—L4、固定/历史 PIT、Experiment/Run、失败运行、安全 Artifact、Ridge/Qlib port、Validation 和 Model Registry 已固定；远端对象、真实来源、生产 native Qlib、回测和组合仍待提取 |
| 删除或真实数据迁移授权 | 未授权 |

## 维护与校验

任何命中本台账范围的文件新增、删除、ORM 表/对象 key、配置、API、Worker 或消费者变化，都必须更新对应行并运行：

```bash
python3 scripts/verify_wealth_quant_migration_inventory.py
```

台账与[迁移重构计划](wealth-quant-migration-plan.md)、[当前能力处置清单](wealth-os-current-capability-inventory.md)和[事实所有权矩阵](wealth-os-fact-ownership.md)冲突时，本台账对“从 WealthOS 迁往 WealthQuant”的技术处置优先；产品需求和 WealthOS 业务事实仍由各自权威文档管理。
