# WealthOS 当前能力处置清单

P02-S04 补全：输入配置选择、冻结与本人授权回读已接通，并通过唯一 Gateway/平台 Worker 构建、选择、保存和恢复固定 Dataset。WealthQuant 提供精确版本和完整闭包搬移，0136 仅保存宿主引用；真实 explicit/三特征/一标签路径完成。S05 公共 readiness、其它股票池缺失依赖、P03 因子桥接分别验收，见[当前交付](wealth-os-fixed-dataset-completion.md)。

类型：代码能力到需求台账的覆盖清单
状态：维护中
最后核验：2026-10-24（P02-S04 固定 Dataset）
计划引用更新：2026-09-12
本文把当前页面、API、应用服务、模型、任务运行和运维能力映射到[需求追踪矩阵](wealth-os-requirement-traceability.md)，并为每项能力指定唯一主处置。模块级结论和差距仍见[当前实现映射](wealth-os-implementation-map.md)，状态字段的分层和迁移风险见[状态语义目录](wealth-os-state-semantics.md)，页面与代码深链的目标入口见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

## 处置语义

| 处置 | 含义 | 约束 |
| --- | --- | --- |
| 复用 | 当前能力和目标边界基本一致 | 仍须按关联需求验收，不等于需求已完成 |
| 改造 | 保留有效代码或事实，但调整对象、契约、入口或边界 | 后续任务必须说明一次性迁移、切换和回退 |
| 退役 | 不进入最终产品，迁移必要历史事实后停止装配或删除 | 本清单不授权立即删除；删除另行批准 |
| 待定 | 当前证据不足以决定长期归属 | 必须记录决策任务，不得默认扩建或静默删除 |

每行可以用多个互不重叠的路径规则表达一项同质能力。主处置只表达当前决策；同一文件不能同时登记两种主处置。需求 ID 指向正式产品需求，阶段和每轮范围统一见[开发计划](wealth-os-development-plan.md)，本清单不另排开发顺序。

## 页面

| 能力 ID | 类别 | 代码范围 | 当前能力 | 需求 ID | 处置 | 依据与下一步 |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-PAGE-001 | 页面 | `apps/web/src/app/page.tsx` | 公开根页面 | HOME-01，SYS-03 | 改造 | 与最终 `/home`、认证后入口和公开边界一起收敛 |
| CAP-PAGE-002 | 页面 | `apps/web/src/app/(auth)/*/page.tsx` | 登录与注册 | SYS-06 | 复用 | 保留身份入口，发布前补恢复和高影响重新验证 |
| CAP-PAGE-003 | 页面 | `apps/web/src/app/(main)/home/page.tsx` | 工作台壳层 | HOME-01，HOME-02，HOME-03 | 改造 | 已切换到 `/home` 并删除 `/dashboard`；解除对旧 Workflow/交易语义的依赖 |
| CAP-PAGE-004 | 页面 | `apps/web/src/app/(main)/data/**/page.tsx` | 数据平台总览及列表、详情页面 | DATA-01，DATA-05，DATA-06，DATA-07，DATA-08，DATA-09，DATA-10，DATA-12 | 改造 | 已建立管线总览和真实资产/来源详情；继续补导入、恢复和发布门禁 |
| CAP-PAGE-007 | 页面 | `apps/web/src/app/(main)/research/**/page.tsx` | 研究模块目录、工作区、创建入口和证券详情 | RES-01，RES-02，RES-03，RES-05，RES-11 | 改造 | P07-S01 已接本人项目、材料与固定结果，P07-S02 已接正反证据与假设版本，P07-S03 已接结论及人工事件候选 |
| CAP-PAGE-009 | 页面 | `apps/web/src/app/(main)/portfolio/**/page.tsx` | 组合模块目录与工作区 | PTF-02，PTF-04，PTF-07，PTF-08 | 改造 | S04 账户与持仓、S06 固定日终估值及 S07 固定区间绩效已接通 |
| CAP-PAGE-010 | 页面 | `apps/web/src/app/(main)/risk/**/page.tsx` | 风险模块目录与工作区 | RSK-01，RSK-03，RSK-06，RSK-09 | 改造 | S08 接入固定风险暴露与限期例外；事项、警报和情景另行交付 |
| CAP-PAGE-011 | 页面 | `apps/web/src/app/(main)/quant/**/page.tsx` | 量化模块目录、工作区和创建入口 | QNT-01，QNT-02，QNT-04，QNT-05，QNT-07 | 改造 | P05-S01 接通固定模型实验规格；S04 接通两条固定验证的比较与历史 |
| CAP-PAGE-012 | 页面 | `apps/web/src/app/(main)/reviews/**/page.tsx` | 复盘工作区 | REV-01，REV-02，REV-03，REV-08 | 改造 | 建立统一 Review 聚合并引用 Decision 和组合计算版本 |
| CAP-PAGE-014 | 页面 | `apps/web/src/app/(main)/settings/**/page.tsx` | 设置、会话和系统状态 | CONN-07，CONN-08，SYS-03，SYS-04，SYS-06，SYS-09，SYS-10 | 改造 | 旧 `/system` 与 `/settings/sessions` 跳转页已删除；后续在设置 canonical IA 内重组连接、偏好、备份、活动和诊断 |
| CAP-PAGE-016 | 页面 | `apps/web/src/app/(main)/tasks/**/page.tsx` | 任务模块目录、本人风险运行控制台与其余工作区框架 | TASK-01，TASK-02，TASK-03，TASK-04，TASK-12 | 改造 | S09 已接 `/tasks/runs` 的真实提交、分页详情、脱敏事件、取消/重试和结果恢复；其余 Task、通知与全局搜索投影按后续轮次接入 |
| CAP-PAGE-017 | 页面 | `apps/web/src/app/(main)/decisions/**/page.tsx` | 投资决策模块目录与工作区 | DEC-01，DEC-02，DEC-05，DEC-09，DEC-10 | 改造 | 接入建议、本人决定、外部事实与对账对象 |

## API

| 能力 ID | 类别 | 代码范围 | 当前能力 | 需求 ID | 处置 | 依据与下一步 |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-API-001 | API | `apps/api/app/main.py` | API 装配、根元数据和 metrics | SYS-03，SYS-06，SYS-10 | 复用 | 保留组合根；后续门禁限制不合规 router 与调度装配 |
| CAP-API-002 | API | `apps/api/app/api/v1/auth.py`，`apps/api/app/api/v1/health.py`，`apps/api/app/api/v1/system.py` | 身份、健康和系统状态端点 | SYS-03，SYS-06，SYS-09，SYS-10 | 复用 | 保留公共能力并补用户可理解的诊断投影 |
| CAP-API-003 | API | `apps/api/app/api/v1/settings.py` | 设置聚合端点 | CONN-07，CONN-08，SYS-04，SYS-06 | 改造 | 拆分个人偏好与 Connection 公共契约 |
| CAP-API-004 | API | `apps/api/app/api/v1/data_platform.py` | 数据平台控制面与查询端点 | DATA-05，DATA-06，DATA-07，DATA-08，DATA-09，DATA-10，DATA-12 | 改造 | L1—L4 核心迁往 WealthQuant；本端点保留 HTTP 鉴权和产品语义并统一通过 QuantGateway 调用 |
| CAP-API-005 | API | `apps/api/app/api/v1/dashboard.py` | 工作台读投影端点 | HOME-01，HOME-02，HOME-03 | 改造 | 建立目标 Home read model 并保持旧接口兼容期 |
| CAP-API-006 | API | `apps/api/app/api/v1/markets.py`，`apps/api/app/api/v1/news.py`，`apps/api/app/api/v1/watchlists.py`，`apps/api/app/api/v1/research_overview.py`，`apps/api/app/api/v1/research_runs.py` | 市场、资料、关注和研究运行端点 | RES-01，RES-02，RES-03，RES-05，RES-11 | 改造 | 引入研究项目、材料、证据、假设和结论目标契约 |
| CAP-API-007 | API | `apps/api/app/api/v1/strategies.py`，`apps/api/app/api/v1/backtests.py`，`apps/api/app/api/v1/quant_runtime.py`，`apps/api/app/api/v1/factor_comparisons.py`，`apps/api/app/api/v1/strategy_versions.py`，`apps/api/app/api/v1/strategy_applications.py`，`apps/api/app/api/v1/model_experiments.py`，`apps/api/app/api/v1/model_comparisons.py` | 策略、模型、回测与 development 权威量化端点 | QNT-02，QNT-04，QNT-05，QNT-07，QNT-09，QNT-10 | 改造 | M6.8 已建立统一 QuantGateway/Worker 入口并关闭重叠旧事件回测与 Qlib 创建入口；P05-S01 接通本人模型实验的只读预检与固定规格登记；P05-S02 复用平台运行入口派发基线；S04 复用公开结果回读并保存有序比较引用 |
| CAP-API-025 | API | `apps/api/app/api/v1/automation_plans.py` | 本人策略计划、预检、触发历史、人工补跑和周期异常 | TASK-03，TASK-07，QNT-05 | 复用 | P06-S02 沿用固定策略申请授权及 ProgramRun 发件箱；S04 使用原触发、运行和结果核验生成站内通知 |
| CAP-API-008 | API | `apps/api/app/api/v1/portfolios.py`，`apps/api/app/api/v1/portfolio_valuations.py`，`apps/api/app/api/v1/portfolio_performance.py`，`apps/api/app/api/v1/policies.py`，`apps/api/app/api/v1/portfolio_optimizations.py`，`apps/api/app/api/v1/rebalance.py` | 组合、政策、优化与再平衡端点 | PTF-02，PTF-04，PTF-05，PTF-06，PTF-10，PTF-12 | 改造 | 建立可信组合入口并移除建议对 OrderPlan 的依赖 P07-S04 真实账户、期初与修正沿用组合 API。S06 新增估值冻结和本人授权回读。S07 只读查询固定区间绩效。 |
| CAP-API-009 | API | `apps/api/app/api/v1/risk.py`， `apps/api/app/api/v1/risk_budgets.py`，`apps/api/app/api/v1/portfolio_risks.py` | 风险指标、规则与预算端点 | RSK-01，RSK-03，RSK-06，RSK-09，RSK-10 | 改造 | 补风险事项、警报、例外和跨模块影响关系 |
| CAP-API-010 | API | `apps/api/app/api/v1/reviews.py` | 复盘端点 | REV-01，REV-02，REV-03，REV-08 | 改造 | 统一 Review 契约并引用当时版本 |
| CAP-API-011 | API | `apps/api/app/api/v1/corporate_actions.py`，`apps/api/app/api/v1/broker_statement_imports.py`，`apps/api/app/api/v1/external_facts.py`，`apps/api/app/api/v1/trading.py` | 公司行动、只读账单导入与交易数据投影 | DATA-01，PTF-03，PTF-11，DEC-09，DEC-10 | 改造 | 仅保留只读导入、手工事实、组合写入回执和对账 P07-S05 接通离线账单与真实账户对账。 |
| CAP-API-012 | API | `apps/api/app/api/v1/jobs.py` | 当前 JobRun 查询、进度与取消端点 | TASK-03，TASK-04，TASK-07，TASK-09，TASK-10，TASK-12 | 改造 | 当前研究执行仍消费；ProgramRun 持久化与 Worker 原子切换后直接删除，不建立兼容 API |
| CAP-API-013 | API | `apps/api/app/api/v1/orders.py`，`apps/api/app/api/v1/brokers.py`，`apps/api/app/api/v1/fx_conversions.py` | 订单、券商和外汇提交端点 | DEC-08，DEC-09，DEC-10，CONN-08 | 退役 | 冻结写入并迁移必要历史事实；删除需独立批准 |
| CAP-API-014 | API | `apps/api/app/api/v1/dev_seed.py` | 开发样本初始化端点 | DATA-01，PTF-02，SYS-05 | 待定 | 在相关开发轮次决定保留测试 fixture 或退役公开端点 |
| CAP-API-015 | API | `apps/web/src/app/api/public-market/route.ts` | Web 公开市场代理 | DATA-12，RES-01，SYS-06 | 改造 | 明确公开数据范围、缓存、新鲜度和错误边界 |
| CAP-API-016 | API | `apps/api/app/api/v1/program_runs.py` | 宿主执行请求、环境目录、本人列表/详情/脱敏事件、取消、读取与恢复 | TASK-03，TASK-04，TASK-12 | 复用 | 已冻结快照、幂等和权限；S08 已接新运行重试和原引用投影修复，保留本人授权与终态不可改写；P05-S03 从本人固定基线派发独立开发验证 |

| CAP-API-026 | API | `apps/api/app/api/v1/research_projects.py` | 本人研究项目与材料、固定 ProgramRun 引用 | RES-03，RES-05 | 复用 | P07-S01 登记引用与撤回。S02 登记证据、假设及处置。S03 提供结论版本、人工事件复核和精确回读 |
| CAP-API-027 | API | `apps/api/app/api/v1/adjustment_proposals.py` | 本人账户固定调整建议登记、列表和详情 | DEC-04 | 复用 | S09 通过固定风险授权进入同一平台 Worker |
| CAP-API-028 | API | `apps/api/app/api/v1/investment_decisions.py` | 本人证据预览、确认、取代、撤回及有界历史 | DEC-02，DEC-06，DEC-07 | 复用 | S10 复用真实账户权限与原生结果验真 |
| CAP-API-029 | API | `apps/api/app/api/v1/decision_outcomes.py` | 本人成交核验、复盘预览与历史回读 | DEC-10，DEC-11，REV-02，REV-08 | 复用 | S11 回读真实账本权限及 S07 区间归因 |

## 应用服务

| 能力 ID | 类别 | 代码范围 | 当前能力 | 需求 ID | 处置 | 依据与下一步 |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-APP-001 | 应用服务 | `apps/api/app/application/data/**/*.py`，`apps/api/app/application/standard_data_catalog.py` | 标准数据产品目录投影 | DATA-05，DATA-06，DATA-07，DATA-08，DATA-09，DATA-10，DATA-12 | 改造 | M6.18C 已删除旧数据应用层；平台只保留产品说明，Snapshot 目录与有界读取进入 QuantGateway |
| CAP-APP-002 | 应用服务 | `apps/api/app/application/data_consumers/*.py` | 旧研究、回测、风险、绩效和交易数据消费者 | DATA-08，QNT-02，PTF-07，RSK-01，DEC-05 | 退役 | M6.18A 已迁移外围消费者，M6.18C 已物理删除重复 consumer package |
| CAP-APP-003 | 应用服务 | `apps/api/app/application/corporate_actions.py`，`apps/api/app/application/market_state_data.py`，`apps/api/app/application/reference_event_data.py` | 公司行动、市场状态与参考事件应用投影 | DATA-05，DATA-06，PTF-03，RES-01 | 复用 | 保留稳定事实与时间语义 |
| CAP-APP-004 | 应用服务 | `apps/api/app/application/dashboard_projection.py` | 工作台组合投影 | HOME-01，HOME-02，HOME-03 | 改造 | 迁移到 Home read model 并去除旧交易/Workflow 假设 |
| CAP-APP-005 | 应用服务 | `apps/api/app/application/quant_gateway.py`，`apps/api/app/application/quant_authority.py`，`apps/api/app/application/quant_purpose.py`，`apps/api/app/application/quant_retirement.py`，`apps/api/app/application/research_data.py`，`apps/api/app/application/research_data_context.py`，`apps/api/app/application/research_overview.py` | QuantGateway 端口、量化用途映射、单一量化权威、退役审计与平台研究数据投影 | RES-03，RES-05，RES-11，QNT-04，QNT-05，QNT-07，QNT-12 | 改造 | M6.17 已删除 legacy/shadow 运行时和后端选择；WealthQuant 恒为技术权威，平台只保留权限、编排、用途映射、业务事实与失败关闭边界 |
| CAP-APP-006 | 应用服务 | `apps/api/app/application/performance_data.py`，`apps/api/app/application/rebalance.py`，`apps/api/app/application/risk_data.py`，`apps/api/app/application/trading_data.py`，`apps/api/app/application/review_workspace.py`，`apps/api/app/application/reviews.py` | 组合、风险、建议、交易和复盘应用投影 | PTF-06，PTF-07，PTF-08，PTF-10，RSK-01，DEC-05，REV-03 | 改造 | 按目标事实所有者拆分读写和版本引用 |
| CAP-APP-007 | 应用服务 | `apps/api/app/application/jobs.py`，`apps/api/app/application/settings_overview.py` | Job 生命周期与设置聚合 | TASK-03，TASK-09，TASK-12，SYS-03，SYS-04 | 改造 | Job 映射 ProgramRun；设置按公共能力重组 |
| CAP-APP-008 | 应用服务 | `apps/api/app/application/orders.py` | 模拟订单与历史订单事实应用服务 | DEC-08，DEC-09，DEC-10 | 改造 | 外部券商操作编排已删除；只保留 simulated/sandbox 命令和历史事实读取 |
| CAP-APP-009 | 应用服务 | `apps/api/app/services/auth.py`，`apps/api/app/services/health.py`，`apps/api/app/services/system_status.py` | 身份、健康和系统状态服务 | SYS-03，SYS-06，SYS-09，SYS-10 | 复用 | 保留公共服务并补统一诊断摘要 |
| CAP-APP-010 | 应用服务 | `apps/api/app/services/corporate_action_lineage.py`，`apps/api/app/services/corporate_actions.py`，`apps/api/app/services/data_platform_quality.py`，`apps/api/app/services/data_platform_sources.py`，`apps/api/app/services/fx_rates.py`，`apps/api/app/services/instrument_classifications.py`，`apps/api/app/services/instrument_identity.py`，`apps/api/app/services/instrument_lifecycle.py`，`apps/api/app/services/market.py`，`apps/api/app/services/market_import.py`，`apps/api/app/services/market_seed.py`，`apps/api/app/services/news.py`，`apps/api/app/services/price_adjustments.py`，`apps/api/app/services/watchlist.py` | 市场、证券、来源、质量和公司行动服务 | DATA-03，DATA-05，DATA-06，DATA-07，DATA-12，RES-01，RES-02，PTF-03 | 复用 | 稳定输入继续复用；入口和领域投影在负责模块收敛 |
| CAP-APP-011 | 应用服务 | `apps/api/app/services/backtests.py`，`apps/api/app/services/external_factor_artifacts.py`，`apps/api/app/services/factor_model_releases.py`，`apps/api/app/services/quant_jobs.py`，`apps/api/app/services/research_quality.py`，`apps/api/app/services/research_runs.py`，`apps/api/app/services/run_artifacts.py`，`apps/api/app/services/strategy_health_alerts.py`，`apps/api/app/services/strategy_lifecycle.py`，`apps/api/app/services/strategy_promotions.py`，`apps/api/app/services/strategy_signals.py` | 历史研究/回测读取、平台治理、原生量化任务和制品引用 | RES-03，RES-11，QNT-02，QNT-04，QNT-06，QNT-07，QNT-09，QNT-10，QNT-12 | 改造 | M6.11 已删除旧 Python writer/执行链；新长量化任务只经 Quant Worker 调用 WealthQuant，平台保留 Job 生命周期、历史读取和研究审阅 |
| CAP-APP-012 | 应用服务 | `apps/api/app/services/brinson_attribution.py`，`apps/api/app/application/portfolio_opening.py`，`apps/api/app/services/factor_exposures.py`，`apps/api/app/services/factor_performance_attribution.py`，`apps/api/app/services/industry_lookthrough.py`，`apps/api/app/services/ledger_snapshots.py`，`apps/api/app/services/policy.py`，`apps/api/app/services/portfolio.py`，`apps/api/app/services/portfolio_optimizations.py`，`apps/api/app/services/position_lots.py`，`apps/api/app/services/rebalance.py`，`apps/api/app/services/reconciliation.py`，`apps/api/app/services/reviews.py`，`apps/api/app/services/risk.py`，`apps/api/app/services/risk_analytics.py`，`apps/api/app/services/risk_budget.py`，`apps/api/app/services/trading.py`，`apps/api/app/services/transaction_costs.py`，`apps/api/app/services/xirr.py` | 组合、绩效、风险、建议、交易与复盘服务 | PTF-03，PTF-04，PTF-06，PTF-07，PTF-08，PTF-10，PTF-11，RSK-01，RSK-06，DEC-05，REV-03 | 改造 | 保留数值与账本能力，拆分正式事实、建议、决定和外部执行记录 P07-S04 复用账本保存人工期初与修正。 |
| CAP-APP-013 | 应用服务 | `apps/api/app/services/jobs.py` | 当前 Job 执行状态服务 | TASK-03，TASK-07，TASK-09，TASK-10，TASK-12 | 改造 | 研究 Worker 仍在使用；ProgramRun 切换后物理删除，不双写、不提供旧 service facade |
| CAP-APP-014 | 应用服务 | `apps/api/app/services/broker_events.py`，`apps/api/app/services/broker_status.py`，`apps/api/app/services/fx_conversions.py`，`apps/api/app/services/market_execution.py`，`apps/api/app/services/orders.py` | 模拟订单、内部换汇计划与历史外部事实投影 | DEC-08，DEC-09，DEC-10，CONN-08 | 改造 | connector、凭证、准入、安全门和自动提交已物理删除；后续只迁移合法历史事实语义 |
| CAP-APP-015 | 应用服务 | `apps/api/app/services/broker_statement_imports.py`，`apps/api/app/application/external_facts.py`，`apps/api/app/application/external_fact_ledger.py` | 券商账单只读导入服务 | DATA-01，PTF-03，PTF-11，DEC-09，DEC-10 | 改造 | 去除登录依赖，保留文件导入、来源证据和对账回执 P07-S05 增加期初匹配、确认及冲销。 |
| CAP-APP-016 | 应用服务 | `apps/api/app/application/task_list.py` | Task/ProgramRun 七视图统一列表读模型、权限过滤与稳定游标 | HOME-02，TASK-01，TASK-02，TASK-03，TASK-04，TASK-12 | 复用 | 直接消费目标事实且不读取旧 Workflow；持久化、API、UI、恢复命令权限和幂等在对应轮次设计实现 |
| CAP-APP-017 | 应用服务 | `apps/api/app/application/task_detail.py` | Task 根详情、ProgramRun 运行证据、时间线与恢复摘要读模型 | TASK-01，TASK-03，TASK-04，TASK-05，TASK-06，TASK-07，TASK-08，TASK-12 | 复用 | 直接组合目标事实并对缺失或受限证据失败关闭；高级内部运行详情、命令权限和幂等在对应轮次设计实现 |
| CAP-APP-018 | 应用服务 | `apps/api/app/application/task_advanced_detail.py` | 独立高级权限下的 runner、AutomationPlan、attempt、执行身份与 checkpoint 诊断投影 | TASK-03，TASK-04，TASK-07，TASK-09，TASK-10，TASK-12 | 复用 | 仅消费目标事实并严格脱敏 lease、input 和 error；持久化、API、UI 与命令授权在对应轮次设计实现 |
| CAP-APP-020 | 应用服务 | `apps/api/app/application/program_runs.py`，`apps/api/app/application/program_run_worker.py`，`apps/api/app/application/program_run_recovery.py`，`apps/api/app/application/program_run_console.py` | S04 固定风险执行请求提交与本人查询 | TASK-03，TASK-04，TASK-12 | 复用 | 权限与快照幂等已接通，S08 已补充有限重跑与恢复，S09 在同一运行仓储上接本人列表、脱敏事件和真实控制台 |
| CAP-APP-019 | 应用服务 | `apps/api/app/application/source_control.py`，`apps/api/app/application/source_control_contracts.py`，`apps/api/app/application/source_credentials.py` | WealthOS 外部来源配置、凭证解析、授权、健康投影、契约与审计用例 | DATA-05，DATA-12，SYS-06，SYS-09 | 复用 | P02-S01 经唯一 Gateway 接公开来源/schema 元数据，配置/依赖/准入/健康分开；未准入在线调用在解析凭证前拒绝，执行接线由 S03 验收 |
| CAP-APP-021 | 应用服务 | `apps/api/app/application/fixed_data.py` | 精确 DataVersion 授权引用、签名分页与有界预览 | DATA-06，DATA-09，DATA-10 | 复用 | P02-S02 经唯一 Gateway 使用公共 describe/query；只保存平台授权，不采集、不复制技术目录或修订算法 |
| CAP-APP-022 | 应用服务 | `apps/api/app/application/data_preparation.py` | 有限范围准备的来源准入、共享意图与精确结果授权登记 | DATA-06，DATA-09，TASK-03，TASK-04 | 复用 | S03 只经同一 ProgramRun/Worker 调公共 RawReadPlan/publish；API 不采集，来源在派发和接收时重验 |
| CAP-APP-023 | 应用服务 | `apps/api/app/application/input_configuration.py`，`apps/api/app/application/dataset_execution.py`，`apps/api/app/application/input_inspection.py`，`apps/api/app/application/dataset_readiness.py`，`apps/api/app/application/factor_execution.py`，`apps/api/app/application/factor_comparison.py` | 精确来源及公共定义选择、配置冻结、本人分页、重新授权回读和固定来源检查 | DATA-06，DATA-07，DATA-09，RES-03 | 复用 | S04 拥有宿主配置与 Dataset 引用；S05 冻结公共策略、投影 readiness/来源、索引本人实际消费，经同一 Worker 验证输入；P03-S02 复用该 Worker 提交及回读固定因子评估 |
| CAP-APP-024 | 应用服务 | `apps/api/app/application/strategy_versions.py`，`apps/api/app/infrastructure/strategy_packages.py`，`apps/api/app/strategy_package_cli.py` | 受管策略安装、固定版本登记和授权解析 | QNT-04，QNT-05 | 复用 | OS-P04-S01 采用受信任单模块安装，统一 Gateway 生成 WealthQuant 技术引用，宿主持有归属、启停与审计 |
| CAP-APP-025 | 应用服务 | `apps/api/app/application/strategy_applications.py` | 固定输入预检、策略申请与再授权 | QNT-04，QNT-05，TASK-03 | 复用 | P04-S02 复用 S01 制品与 P02 固定 Dataset。P04-S03 以同一申请进入 ProgramRun 并授权回读技术结果 |
| CAP-APP-026 | 应用服务 | `apps/api/app/application/strategy_comparison.py` | 固定策略比较与人工结论 | QNT-04，QNT-05 | 复用 | 复用本人运行授权与原生制品 reader，审计人工结论与版本 |
| CAP-APP-027 | 应用服务 | `apps/api/app/application/model_experiments.py`，`apps/api/app/application/model_comparisons.py`，`apps/api/app/application/model_adoptions.py` | 本人模型实验预检、授权复核、固化与回读，以及固定验证比较与策略模型决定 | QNT-05，QNT-09 | 复用 | P05-S01 保存业务上下文和技术身份回执；S04 核对口径及回读比较历史，S05 按策略版本登记采用与回滚 |
| CAP-APP-028 | 应用服务 | `apps/api/app/application/automation_plans.py` | 本人周期计划配置、审计、交易日历与固定输入就绪 | TASK-03，TASK-07，QNT-05 | 复用 | P06-S01 通过同一 Gateway 消费日历和就绪结果，后续轮次派发 |
| CAP-APP-029 | 应用服务 | `apps/api/app/application/automation_scheduler.py` | 到期扫描、按计划互斥、错过与人工补跑 | TASK-03，TASK-07，QNT-05 | 复用 | P06-S02 将触发与实际 ProgramRun 同事务保存，补跑独立记录实际时点 |
| CAP-APP-030 | 应用服务 | `apps/api/app/application/research_projects.py`，`apps/api/app/application/research_judgments.py`，`apps/api/app/application/research_synthesis.py` | 项目幂等登记、引用授权校验和审计、证据、假设版本、结论版本及人工事件处置 | RES-03，RES-05 | 复用 | 原生制品沿用 ProgramRun 授权和有界读取 |
| CAP-APP-031 | 应用服务 | `apps/api/app/application/portfolio_valuation.py` | 真实账本冻结、固定价读取与本人估值回读 | PTF-07 | 复用 | P07-S06 复用账本版本、固定行情授权及同一 Gateway；批量准备继续使用平台 Worker |
| CAP-APP-032 | 应用服务 | `apps/api/app/application/portfolio_performance.py` | 授权固定区间、确认账单与精确基准 | PTF-08 | 复用 | S07 通过唯一 Gateway 回读原生绩效及金额归因 |
| CAP-APP-033 | 应用服务 | `apps/api/app/application/portfolio_risk.py`，`apps/api/app/application/portfolio_risk_data.py` | 固定已确认账本、收盘窗口、阈值与人工处置 | RSK-01，RSK-06，RSK-09 | 复用 | S08 复用现有 risk.calculate ProgramRun 与同一 Gateway |
| CAP-APP-034 | 应用服务 | `apps/api/app/application/adjustment_proposals.py` | 冻结估值、风险、换手与成本假设，回读适用状态 | DEC-04 | 复用 | S09 由唯一 Gateway 调用 WealthQuant 公共优化与成本能力 |
| CAP-APP-035 | 应用服务 | `apps/api/app/application/investment_decisions.py` | 人工决定验真及生命周期事务 | DEC-03，DEC-06，DEC-07 | 复用 | 在保存时核对冻结证据、阈值与现有决定，保存人工处置和审计 |
| CAP-APP-036 | 应用服务 | `apps/api/app/application/decision_outcomes.py`，`apps/api/app/application/decision_outcome_evidence.py` | 成交行归属、冻结核验、复盘版本与改进行动 | DEC-10，DEC-11，REV-02，REV-03，REV-08 | 复用 | 归因沿用 S07，核验不写真实账本 |

## 模型与领域契约

| 能力 ID | 类别 | 代码范围 | 当前能力 | 需求 ID | 处置 | 依据与下一步 |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-MODEL-001 | 模型 | `apps/api/app/domain/data/**/*.py`，`apps/api/app/infrastructure/data/*models.py`，`apps/api/app/infrastructure/data/materialized_standard_data.py` | 旧数据平台领域对象与 L1/L2 分区、Snapshot 持久化模型 | DATA-03，DATA-05，DATA-06，DATA-07，DATA-08，DATA-09，DATA-10，DATA-12 | 退役 | M6.18C 已物理删除；L1—L4 技术事实与模型只归 WealthQuant |
| CAP-MODEL-013 | 模型 | `apps/api/app/models/source_control.py` | 外部来源配置、凭证引用、启停、健康观察与审计 | DATA-05，DATA-12，SYS-06，SYS-09 | 复用 | M6.18B 已从 `wealth_data` 拆出；不得保存 SourceStream、payload、分区、Snapshot 或质量事实 |
| CAP-MODEL-002 | 模型 | `apps/api/app/models/auth.py` | 用户、角色、会话和审计模型 | SYS-06，SYS-09 | 复用 | 保留身份与审计事实 |
| CAP-MODEL-003 | 模型 | `apps/api/app/models/market.py`，`apps/api/app/models/corporate_action.py` | 证券、市场和公司行动模型 | DATA-03，DATA-05，DATA-06，PTF-03，RES-01 | 复用 | 保留稳定身份和参考事实 |
| CAP-MODEL-004 | 模型 | `apps/api/app/models/research.py`，`apps/api/app/models/news.py`，`apps/api/app/models/watchlist.py` | 研究运行、新闻和关注列表模型 | RES-01，RES-02，RES-03，RES-05，RES-11 | 改造 | 新建研究聚合并保留现有运行/列表兼容引用 |
| CAP-MODEL-006 | 模型 | `apps/api/app/models/ledger.py`，`apps/api/app/models/portfolio_opening.py`，`apps/api/app/domain/portfolio_opening.py`，`apps/api/app/models/portfolio.py`，`apps/api/app/models/policy.py`，`apps/api/app/models/optimization.py`，`apps/api/app/models/rebalance.py` | 账本、组合、政策、优化和再平衡模型 | PTF-02，PTF-03，PTF-04，PTF-05，PTF-06，PTF-10，PTF-11，PTF-12，RSK-01，RSK-06 | 改造 | 保留事实和计算，移除建议对订单模型的结构依赖 0150 增加期初版本来源记录。 |
| CAP-MODEL-007 | 模型 | `apps/api/app/models/review.py` | 日、月、交易、回撤和错误复盘模型 | REV-01，REV-02，REV-03，REV-04，REV-08 | 改造 | 建立统一 Review 与 Decision 引用，不覆盖历史具体表 |
| CAP-MODEL-008 | 模型 | `apps/api/app/models/job.py`，`apps/api/app/models/workflow.py` | 当前 Job 执行模型与 Workflow 只读迁移来源 | TASK-01，TASK-02，TASK-03，TASK-05，TASK-08，TASK-12 | 改造 | Workflow 产品面已删除；ORM 只供一次性数据审计，验证迁移后删除。Job 在 Worker 原子切换后删除；Data/Research domain run 保留 |
| CAP-MODEL-009 | 模型 | `apps/api/app/models/broker_statement.py`，`apps/api/app/models/external_fact.py`，`apps/api/app/domain/external_facts.py` | 券商账单导入模型 | DATA-01，PTF-03，PTF-11，DEC-09，DEC-10 | 改造 | 定位为只读外部事实导入和对账证据 0151 保存真实账本确认和冲销回执。 |
| CAP-MODEL-010 | 模型 | `apps/api/app/models/broker.py`，`apps/api/app/models/order.py`，`apps/api/app/models/fx_conversion.py` | 券商凭证、订单和外部外汇执行模型 | DEC-08，DEC-09，DEC-10，CONN-08 | 退役 | 迁移必要历史事实后只读归档或删除，删除另行审批 |
| CAP-MODEL-011 | 模型 | `apps/api/app/domain/task.py`，`apps/api/app/schemas/task.py` | 用户 Task 纯领域对象、状态机、权限与 schema | TASK-01，TASK-02，TASK-05，TASK-06，TASK-08，TASK-11，TASK-12 | 复用 | 已有目标契约；后续只在其上增加持久化和应用层，不接受旧 Workflow/Job 状态兼容字段 |
| CAP-MODEL-012 | 模型 | `apps/api/app/domain/program_run.py`，`apps/api/app/domain/risk_execution.py`，`apps/api/app/domain/data_preparation.py`，`apps/api/app/domain/run_migration.py`，`apps/api/app/schemas/program_run.py`，`apps/api/app/models/program_run.py` | ProgramRun 领域对象、S04 风险聚合存储与旧运行一次性迁移计划 | TASK-03，TASK-04，TASK-07，TASK-09，TASK-10，TASK-12 | 复用 | 已有目标契约与离线证据映射；具体领域 run 只通过稳定引用关联，不合表、不接受旧状态或运行时兼容字段 |
| CAP-MODEL-014 | 模型 | `apps/api/app/models/fixed_data.py` | 固定数据版本的平台授权引用 | DATA-06，DATA-09，DATA-10 | 复用 | 0134 绑定受管 workspace_key，0135 关联宿主准备运行以重新校验来源限制；技术 Schema、分区与来源记录归 WealthQuant |
| CAP-MODEL-015 | 模型 | `apps/api/app/domain/input_configuration.py`，`apps/api/app/domain/dataset_execution.py`，`apps/api/app/domain/dataset_readiness.py`，`apps/api/app/domain/factor_execution.py`，`apps/api/app/domain/factor_observation_scope.py`，`apps/api/app/models/input_configuration.py`，`apps/api/app/domain/factor_comparison.py`，`apps/api/app/models/factor_comparison.py` | 宿主输入选择规则与不可变业务配置 | DATA-06，DATA-09，RES-03 | 复用 | 0135 保存 owner/configuration_hash/冻结正文，明确区别于量化 Dataset 和技术 Run；无量化 writer。因子历史与截面读取按宿主规则限制证券范围、日期区间和预热预算 |
| CAP-MODEL-016 | 模型 | `apps/api/app/domain/strategy_versions.py`，`apps/api/app/models/strategy_version.py` | 受管策略安装清单与本人固定策略版本 | QNT-04，QNT-05 | 复用 | 0139 保存制品、环境绑定及归属，使用单独的启停修订号 |
| CAP-MODEL-017 | 模型 | `apps/api/app/domain/strategy_applications.py`，`apps/api/app/domain/strategy_runs.py`，`apps/api/app/models/strategy_application.py` | 策略申请、运行快照及结果投影 | QNT-04，QNT-05，TASK-03 | 复用 | 0140 保存本人申请、计划、固定输入与摘要，不复制 Dataset 或策略技术对象正文 |
| CAP-MODEL-018 | 模型 | `apps/api/app/domain/fixed_backtest.py`，`apps/api/app/domain/fixed_backtest_details.py` | 固定回测引用、输入及展示投影 | QNT-05，TASK-03 | 复用 | 沿用 ProgramRun，保存原生策略引用和回测请求摘要；技术结果由 WealthQuant 保存 |
| CAP-MODEL-019 | 模型 | `apps/api/app/domain/strategy_comparison.py`，`apps/api/app/models/strategy_comparison.py` | 固定策略比较与人工复核 | QNT-04，QNT-05 | 复用 | 领域层持有对照和复核契约，0141 保存本人有序运行对、证据摘要、人工理由与版本 |
| CAP-MODEL-020 | 模型 | `apps/api/app/models/model_experiment.py`，`apps/api/app/domain/model_experiments.py`，`apps/api/app/domain/model_baseline.py`，`apps/api/app/domain/model_validation.py`，`apps/api/app/models/model_comparison.py`，`apps/api/app/domain/model_comparison.py`，`apps/api/app/domain/model_adoption.py`，`apps/api/app/models/strategy_model_decision.py` | 本人固定模型实验规格、基线、开发验证、模型比较与采用 | QNT-05，QNT-09 | 复用 | 0142 保存用途、计划、固定引用及有界回执；基线与开发验证沿用 ProgramRun，独立保存状态和引用；0143 登记有序比较引用及摘要，0144 登记人工决定和固定模型引用 |
| CAP-MODEL-022 | 模型 | `apps/api/app/domain/research_projects.py`，`apps/api/app/domain/research_judgments.py`，`apps/api/app/models/research_project.py`，`apps/api/app/models/research_judgment.py`，`apps/api/app/domain/research_synthesis.py`，`apps/api/app/models/research_synthesis.py` | 私有研究项目、外部定位及固定结果引用 | RES-03，RES-05 | 复用 | 0147 保存本人项目、可得时间、原运行摘要与撤回状态，0148 保存证据与假设，0149 保存结论版本与人工事件候选 |
| CAP-MODEL-021 | 模型 | `apps/api/app/domain/automation_plans.py`，`apps/api/app/models/automation_plan.py` | 本人周期计划、固定规格、启停修订与触发登记 | TASK-03，TASK-07，QNT-05 | 复用 | 0145 保存固定规格，0146 保存触发、错过及实际 ProgramRun 引用 |
| CAP-MODEL-023 | 模型 | `apps/api/app/domain/portfolio_valuation.py`，`apps/api/app/models/portfolio_valuation.py` | 固定组合估值输入、业务回执及原生快照 | PTF-07 | 复用 | 0152 保存已确认时点、行情和汇率证据，所有数值由 WealthQuant 返回 |
| CAP-MODEL-024 | 模型 | `apps/api/app/domain/portfolio_performance.py` | 固定区间请求及可追溯结果展示 | PTF-08 | 复用 | S07 使用现有估值与账单凭据，无新增 ORM |
| CAP-MODEL-025 | 模型 | `apps/api/app/domain/portfolio_risk.py`，`apps/api/app/models/portfolio_risk.py` | 组合风险业务记录与限期例外 | RSK-01，RSK-06，RSK-09 | 复用 | 0153 保存输入、业务阈值及例外，技术值保持原运行引用 |
| CAP-MODEL-026 | 模型 | `apps/api/app/models/adjustment_proposal.py`，`apps/api/app/domain/adjustment_proposals.py` | 调整建议、业务适用状态及有界技术结果 | DEC-04 | 复用 | 0154 保存平台业务引用，技术证据保存在原 ProgramRun 投影 |
| CAP-MODEL-027 | 模型 | `apps/api/app/models/investment_decision.py`，`apps/api/app/domain/investment_decisions.py` | 正式决定、冻结证据及撤回与取代关系 | DEC-06，DEC-07 | 复用 | 0155 记录当前决定与历史版本，S11 关联外部核验证据 |
| CAP-MODEL-028 | 模型 | `apps/api/app/models/decision_outcome.py`，`apps/api/app/domain/decision_outcomes.py` | 固定核验、复盘、改进行动及唯一当前成交归属 | DEC-11，REV-02，REV-08 | 复用 | 0156 保留原决定、成交、状态与后继复核 |

## 任务与程序运行

| 能力 ID | 类别 | 代码范围 | 当前能力 | 需求 ID | 处置 | 依据与下一步 |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-TASK-004 | 任务 | `apps/api/app/workers/program_run_tasks.py` | 风险、固定输入、因子、策略与固定回测运行的统一派发、隔离执行与失联维护 | TASK-03，TASK-07，TASK-09，TASK-12 | 复用 | 复用平台 Celery Worker 和唯一 Gateway，不写旧 JobRun |
| CAP-TASK-001 | 任务 | `apps/api/app/workers/data/**/*.py`，`apps/api/app/workers/data_celery_app.py`，`apps/api/app/workers/data_platform_tasks.py` | 数据 durable Worker、outbox、调度和恢复 | DATA-06，DATA-07，CONN-09，TASK-03，TASK-07，TASK-09，TASK-10，TASK-12 | 改造 | 数据执行用例迁往 WealthQuant；Celery、outbox 投递、ProgramRun 和平台恢复入口留在 WealthOS adapter |
| CAP-TASK-002 | 任务 | `apps/api/app/workers/celery_app.py`，`apps/api/app/workers/dispatcher.py`，`apps/api/app/workers/quant_tasks.py`，`apps/api/app/workers/pdf_text_runner.py`，`apps/api/app/workers/performance_tasks.py`，`apps/api/app/jobs/**/*.py` | Quant Worker、绩效、PDF 与任务恢复 | RES-03，QNT-03，QNT-04，PTF-07，TASK-03，TASK-07，TASK-09，TASK-12 | 改造 | M6.11 后 Dispatcher 投递四类 `quant_*`；S05 另接宿主 ProgramRun 风险消息；旧 Research task 与 Sandbox 已删除，平台继续统一 Job 生命周期和恢复 |

## 运维

| 能力 ID | 类别 | 代码范围 | 当前能力 | 需求 ID | 处置 | 依据与下一步 |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-OPS-001 | 运维 | `compose*.yml` | 多环境 Compose 与 Worker/Scheduler 装配 | CONN-04，TASK-09，SYS-03，SYS-08，SYS-10 | 改造 | 保留多环境基线，移除 broker 默认装配并补目标环境验收 |
| CAP-OPS-002 | 运维 | `scripts/wealth-os`，`Makefile` | 统一开发、测试、验证、部署和 M6.1 生产只读盘点入口 | SYS-03，SYS-07，SYS-08，SYS-10 | 复用 | 继续作为唯一管理入口；inventory 强制使用只读采集器、显式确认和脱敏报告 |
| CAP-OPS-003 | 运维 | `.github/workflows/*.yml`，`scripts/ops/release_preflight.py` | CI 与部署准入 | TASK-09，SYS-03，SYS-08，SYS-10 | 改造 | 校验发布包、解析后角色配置与镜像身份；目标环境仍须补迁移、回滚和发布批准证据 |
| CAP-OPS-004 | 运维 | `scripts/ops/backup_postgres.sh`，`scripts/ops/restore_postgres.sh`，`scripts/ops/postgres_backup_manifest.py`，`scripts/ops/runtime_backup.py`，`scripts/ops/sync_minio.sh`，`infra/backup/README.md` | PostgreSQL 与本地运行时备份恢复 | SYS-07，SYS-08 | 改造 | 联合备份按停写窗口封存，隔离恢复后通过 API 回读、重建投影并由平台 Worker 重跑；远程对象存储和配置恢复按目标环境取证 |
| CAP-OPS-005 | 运维 | `scripts/ops/backup_clickhouse.sh` | 旧 ClickHouse 备份脚本 | SYS-08 | 退役 | 当前运行栈无 ClickHouse，确认无保留数据后再删除 |
| CAP-OPS-006 | 运维 | `scripts/ops/deploy_local.sh`，`scripts/ops/healthcheck.sh` | 旧运维兼容包装 | SYS-03，SYS-10 | 退役 | 观察期后移除，调用方迁到 `scripts/wealth-os` |
| CAP-OPS-007 | 运维 | `infra/caddy/Caddyfile`，`infra/docker/*.Dockerfile` | 反向代理和 API/Web 镜像 | SYS-03，SYS-06，SYS-10 | 复用 | 保留构建与代理基线，目标环境另做 TLS/网络验收 |
| CAP-OPS-008 | 运维 | `infra/grafana/dashboards/data-platform.json`，`infra/grafana/provisioning/**/*.yml` | 数据平台仪表板和 Grafana provisioning | DATA-07，DATA-12，SYS-03，SYS-10 | 复用 | 保留数据健康与低基数可观测性 |
| CAP-OPS-009 | 运维 | `infra/grafana/dashboards/wealth-quant-overview.json` | WealthQuant 总览仪表板 | TASK-03，SYS-03，SYS-10 | 改造 | 重命名并按 Task/ProgramRun、连接、备份和产品健康重组 |
| CAP-OPS-011 | 运维 | `infra/quant-candidate/*`，`infra/quant-development/*`，`scripts/verify_wealth_quant_development.py`，`scripts/verify_wealth_quant_release_bundle.py` | 源码开发装配、历史候选与发布包独立校验 | SYS-03，SYS-10 | 复用 | development 的风险运行、源码身份与控制台已按 S10 验收；旧领域端口继续按轮次阻断，发布制品单独准入 |
| CAP-OPS-010 | 运维 | `infra/prometheus/**/*.yml` | Prometheus 抓取、告警与规则测试 | DATA-07，DATA-12，TASK-11，SYS-02，SYS-03，SYS-10 | 复用 | 保留监控基线，后续扩展跨模块告警定位 |

## 覆盖校验

以下命令校验六类当前文件均恰好命中一个能力行、能力 ID 唯一、路径规则有效、处置合法，并且所有需求 ID 都存在于需求追踪矩阵：

```bash
python3 scripts/verify_wealth_os_implementation_map.py
```

当前文件基线为 17 个页面、27 个 API/route 入口文件、72 个应用服务文件、22 个模型/领域模型文件、10 个任务运行文件和 33 个运维文件，共 181 个代码与运维锚点，由 74 项互斥规则覆盖。新增、移动或删除这些范围内的文件时必须同步本清单；校验器不以总数替代逐路径覆盖。
