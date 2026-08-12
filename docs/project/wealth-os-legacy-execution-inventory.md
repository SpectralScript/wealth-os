# WealthOS 遗留外部执行路径与数据处置清单

类型：历史代码审计、当前负向门禁与迁移输入
状态：P00-G02-T07 已完成源码物理删除；数据库迁移与数据销毁未执行
最后核验：2026-08-12
权威范围：当前 broker、order、trading、rebalance、live admission、credential、connector、Worker/Scheduler、Compose、CLI、Web 与测试的生产可达性

本文保留 T03 审计基线，并记录 T05 对生产入口、调度和部署装配的隔离结果；T06 的逐表、逐状态结论见[最终处置清单](wealth-os-legacy-execution-disposition.md)。本文不授予删除、数据迁移、生产配置变更或外部调用权限。产品永久边界仍以[产品边界](../overview/product-boundaries.md)为准；文档冲突见[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)。

## 1. T03 审计基线与 T05 处置结论

T03 发现当时的代码不能被证明为“无券商写接口”：它存在一条完整、条件可达的 IBKR Client Portal 换汇写链，以及多组用于凭证、准入、连接和真实执行的生产路由与数据模型。下列调用图是 T05 的处置输入，不表示这些入口在当前生产组合根仍然可达。

最严重的事实不是单一 UI 按钮，而是默认运行拓扑与 Worker 状态机的组合：

```text
Web 调仓页
  -> POST /api/v1/portfolios/{portfolio_id}/fx-conversions/{plan_id}/broker-submissions
  -> create_broker_fx_submission（仅此处检查 live 开关、安全门和准入）
  -> fx_conversion_submissions.status = pending_submission
  -> broker-scheduler（基础 Compose 默认服务；15 秒）
  -> wealth_quant.broker.process_fx_submissions
  -> process_due_broker_fx_submissions
  -> process_broker_fx_submission（不重新检查 broker_live_trading_enabled）
  -> BrokerFxConnector.submit / confirm
  -> POST connector /v1/accounts/{account}/fx-conversions[/confirm]
  -> IbkrClientPortalFxProvider.submit / confirm
  -> POST IBKR /iserver/account/{account}/orders 或 /iserver/reply/{reply_id}
```

因此，单靠 `BROKER_LIVE_TRADING_ENABLED=false` 无法关闭旧链路。T05 已同时关闭 UI、API 创建入口、调度、Worker 装配和部署配置，并让旧环境变量失效；T06 已对遗留源码和可能存在的历史/在途数据形成最终分类，但未执行迁移或删除。

股票订单链与上述 FX 链不同：`submit_order_plan` 和 `cancel_order` 保留可注入 `BrokerAdapter` 的外部写扩展点，但默认装配只返回内存 `PaperBrokerAdapter`，QMT/PTrade agent 目前只装配 `UnavailableDomesticSnapshotProvider`，没有订单写 endpoint，也没有默认真实股票券商适配器。它仍与最终边界冲突并须隔离，但不能误报为当前已有可调用的 QMT/PTrade 下单实现。

IBKR Flex 与 Futu OpenD 代码只解析用户已离线导出的 XML/CSV，不发网络请求；broker statement 导入、人工外部事实和对账数据应迁移保留。真正需要删除候选的是登录/凭证/准入/connector/外部提交能力，而不是历史成交、账单、对账和公司行动事实。

## 2. 生产可达性口径

| 代码 | 含义 |
| --- | --- |
| `CONDITIONAL_EXTERNAL_WRITE` | 入口和实现已装配；满足数据库状态、认证、配置或外部 session 条件后会发外部写请求。默认 false/空配置不是不可达证明。 |
| `CONDITIONAL_EXTERNAL_READ` | 默认调度或路由已装配；配置 endpoint/token 和目标记录后会访问外部只读接口。 |
| `DEFAULT_EXTERNAL_READ` | 默认运行可直接发外部只读请求；本次没有发现无需配置即可工作的券商路径。 |
| `DEFAULT_INTERNAL_WRITE` | 当前 API/UI 可达并写内部数据库，但本行本身不发外部写请求；可能为外部链准备状态。 |
| `DORMANT_EXTENSION` | 抽象、路由壳或注入点存在，但默认组合根没有真实 provider/adapter 实现。 |
| `OFFLINE_ONLY` | 只处理用户提供的离线文件或内存模拟，无网络副作用。 |
| `READ_ONLY` | 只读投影或列表，不改变内部/外部事实。 |

“生产”指 `app.main`、基础 Compose、部署 CLI 和 production image 的正常组合结果，不以当前机器是否启动 Docker 代替代码可达性。处置列已供 T04 建立门禁，并继续作为 T05/T06 的输入。T06 建档时 `删除候选` 尚不等于授权；用户现已通过 `DEC-20260812-03` 批准 T07 物理删除 PaperBroker 与真实 connector 源码，并确认没有需迁移的 connector 历史数据。数据、secret 和 volume 不因源码授权自动删除。

## 3. 可证明调用图

| ID | 路径类型 | 入口与调用方 | 调用链 | 外部副作用 | 内部数据表 | 调度/配置 | 主要测试 | 生产可达性 | 建议处置 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LEG-PATH-001 | 生产装配 | `apps/api/app/main.py` | `create_app -> include_router(fx_conversions/rebalance/orders/trading/brokers/broker_statement_imports)` | 无；无条件公开下列路由 | 下列所有表 | 无 feature flag | `apps/api/tests/test_architecture_boundaries.py` | DEFAULT_INTERNAL_WRITE | 隔离 |
| LEG-PATH-002 | 股票提交扩展点 | `POST /api/v1/orders/plans/{plan_id}/approve`、Web `approveOrderPlan` | `approve_order_plan_use_case -> approve_order_plan -> submit_order_plan -> BrokerAdapter.submit_order`；默认 `_default_broker_adapter` 仅返回 `PaperBrokerAdapter` | 默认仅内存 paper；注入真实 adapter 时可写外部券商 | `order_plans`、`orders`、账户/持仓预占、审计 | `BROKER_LIVE_TRADING_ENABLED`、live admission、安全门 | `test_order_state_machine.py`、`test_broker_adapter.py`、`trading-center.test.tsx` | DORMANT_EXTENSION | 迁移 |
| LEG-PATH-003 | 股票撤单扩展点 | `POST /api/v1/orders/{order_id}/cancel`、Web `cancelOrder` | `cancel_order_use_case -> cancel_order -> BrokerAdapter.cancel_order`；默认仅 paper | 默认仅内存 paper；注入真实 adapter 时可写外部券商 | `orders`、`order_plans`、`broker_order_events`、审计 | 依赖既有非 simulated 订单与 broker order ID | `test_order_state_machine.py`、`test_broker_adapter.py` | DORMANT_EXTENSION | 迁移 |
| LEG-PATH-004 | 模拟成交 | `POST /api/v1/orders/{order_id}/simulate-fill` | `simulate_order_fill_use_case -> simulate_fill_order -> SimulatedBrokerAdapter` | 无；确定性内存模拟 | `orders`、`order_plans`、`trades`、position/lot/cash、审计 | 仅允许 `broker_type=simulated` | `test_order_state_machine.py`、`trading-center.test.tsx` | DEFAULT_INTERNAL_WRITE | 保留 |
| LEG-PATH-005 | 人工订单回报 | `POST /api/v1/orders/{order_id}/broker-events` | `ingest_order_broker_event_use_case -> ingest_broker_order_event -> apply_trade_to_account/position/lot_ledger` | 无出站写；接收人工/外部事实 | `broker_order_events`、`orders`、`trades`、position/lot/cash、审计 | admin/trader 认证 | `test_broker_api.py`、`test_broker_webhooks.py`、`test_order_state_machine.py` | DEFAULT_INTERNAL_WRITE | 迁移 |
| LEG-PATH-006 | 再平衡转订单 | `POST /api/v1/rebalance/proposals/{proposal_id}/convert`、Web `convertRebalanceProposal` | `convert_rebalance_use_case -> convert_rebalance_to_order_plans -> create_order_plan` | 无直接外部写；生成可继续审批/提交的订单草稿 | `rebalance_proposals`、`rebalance_legs`、`order_plans`、审计 | 建议须 approved；无单独 feature flag | `test_trading_api.py`、`trading-rebalance-panel.test.tsx` | DEFAULT_INTERNAL_WRITE | 迁移 |
| LEG-PATH-007 | 创建真实 FX 提交 | `POST /api/v1/portfolios/{portfolio_id}/fx-conversions/{plan_id}/broker-submissions` | `post_broker_fx_submission -> create_broker_fx_submission -> _require_broker_safety`；写入 pending 后由 LEG-PATH-008 消费 | 请求本身不联网；确定性创建后续外部写工作项 | `fx_conversion_plans`、`fx_conversion_submissions`、账户现金预占、审计 | `BROKER_LIVE_TRADING_ENABLED`、bindings、admissions、switches、endpoint/token 由 Worker 使用 | `test_architecture_boundaries.py`、`test_ibkr_connector.py`、`trading-rebalance-panel.test.tsx` | CONDITIONAL_EXTERNAL_WRITE | 删除候选 |
| LEG-PATH-008 | 自动 FX 提交 | 基础 Compose `broker-scheduler` / `broker-worker` | `beat -> wealth_quant.broker.process_fx_submissions -> broker_tasks -> broker_operations -> process_due_broker_fx_submissions -> process_broker_fx_submission -> BrokerFxConnector.submit` | HTTP POST connector `/v1/accounts/{account}/fx-conversions`，可继续写 IBKR | `fx_conversion_submissions`、`fx_conversion_broker_events`、`fx_conversion_plans`、审计 | 默认 15 秒；Worker 有 endpoint/token；处理函数不复核 live 开关 | `test_ibkr_connector.py`、`test_compose_config.sh` | CONDITIONAL_EXTERNAL_WRITE | 删除候选 |
| LEG-PATH-009 | 自动 FX 警告确认 | `POST .../broker-submissions/{submission_id}/confirm`、Web `confirmBrokerFxConversionSubmission` | `request_broker_fx_confirmation -> status=confirmation_pending -> Worker -> BrokerFxConnector.confirm` | HTTP POST connector `/fx-conversions/confirm`，可继续 POST IBKR reply | `fx_conversion_submissions`、`fx_conversion_broker_events`、`fx_conversion_plans`、审计 | 同 LEG-PATH-008；人工确认不等于手工外部执行 | `test_ibkr_connector.py`、`trading-rebalance-panel.test.tsx` | CONDITIONAL_EXTERNAL_WRITE | 删除候选 |
| LEG-PATH-010 | FX 状态与结算轮询 | 已提交/未知/待结算记录，由 `broker-scheduler` 扫描 | `process_broker_fx_submission -> _poll_and_apply_status -> BrokerFxConnector.status -> record_cash_movement` | HTTP GET connector 订单/成交/ledger；无外部写，但会按响应落内部结算 | `fx_conversion_submissions`、`fx_conversion_broker_events`、`fx_conversion_executions`、cash movements、审计 | 默认 15 秒；endpoint/token | `test_ibkr_connector.py` | CONDITIONAL_EXTERNAL_READ | 迁移 |
| LEG-PATH-011 | 主动账户补拉 | `broker-scheduler` 的 `wealth_quant.broker.reconcile_due` | `reconcile_due_broker_accounts -> BrokerConnectorSnapshotPuller.pull_snapshot -> GET /v1/accounts/{account}/snapshot -> reconcile_broker_account_snapshot` | HTTP GET connector；无外部写 | bindings、positions/lots/cash、orders/trades、`reconciliation_runs/issues`、审计 | 默认 900 秒；endpoint/token | `test_broker_connector.py`、`test_broker_accounts.py`、`test_compose_config.sh` | CONDITIONAL_EXTERNAL_READ | 隔离 |
| LEG-PATH-012 | 券商订单 webhook | `POST /api/v1/brokers/webhooks/.../orders/{broker_order_id}` | `verify_broker_webhook -> ingest_broker_order_event -> apply_trade_to_account/position/lot_ledger` | 无出站写；接收外部回报 | `broker_order_events`、`orders`、`trades`、position/lot/cash、审计 | webhook secret/tolerance；路由无条件装配 | `test_broker_webhooks.py`、`test_broker_api.py` | DEFAULT_INTERNAL_WRITE | 迁移 |
| LEG-PATH-013 | 券商账户快照 webhook | `POST /api/v1/brokers/webhooks/connections/{connection_id}/accounts/{external_account_id}/snapshot` | `verify_connection_webhook -> ingest_broker_account_snapshot -> reconcile_broker_account_snapshot` | 无出站写；接收外部账户事实 | bindings、positions/lots/cash、orders/trades、reconciliation、shadow observation、审计 | per-connection webhook secrets | `test_broker_webhooks.py`、`test_broker_accounts.py`、`test_broker_admissions.py` | DEFAULT_INTERNAL_WRITE | 迁移 |
| LEG-PATH-014 | 券商凭证仓 | `GET/POST/DELETE /api/v1/brokers/connections/{id}/credentials` 与 `/rewrap`、Web credential dialog | `brokers route -> build_broker_credential_vault -> upsert/rewrap/revoke_broker_credential -> BrokerCredentialVault` | 无券商网络请求；接收、加密、解密并持久化券商 secret | `broker_credentials`、`broker_connections`、审计 | `BROKER_CREDENTIAL_MASTER_KEYS`、current key ID | `test_broker_credentials.py`、`test_broker_vault.py`、`settings-center.test.tsx` | DEFAULT_INTERNAL_WRITE | 删除候选 |
| LEG-PATH-015 | 真实交易准入 | `GET/POST /api/v1/brokers/live-admissions`、`POST .../{id}/revoke`、Web admission dialog | `create/revoke_broker_live_admission -> evaluate_shadow_readiness`；订单/FX safety 查询 active admission | 无券商网络请求；创建真实执行授权事实 | `broker_live_admissions`、`broker_shadow_observations`、bindings、审计 | live 开关、QMT/PTrade allowlist、production binding | `test_broker_admissions.py`、`settings-center.test.tsx` | DEFAULT_INTERNAL_WRITE | 删除候选 |
| LEG-PATH-016 | 连接与安全控制面 | `/brokers/account-bindings`、`/safety-switches`、`/reconciliations`、`/reconciliation-issues` | `brokers route -> broker_accounts/broker_safety/reconciliation services` | 无直接券商写；为 LEG-PATH-002/007/011 提供绑定、阻断与对账状态 | `broker_connections`、`broker_account_bindings`、`broker_safety_switches`、`reconciliation_runs/issues`、审计 | API 无 feature flag | `test_broker_api.py`、`test_broker_safety.py`、`test_broker_accounts.py` | DEFAULT_INTERNAL_WRITE | 迁移 |
| LEG-PATH-017 | IBKR connector API | development profile `ibkr-connector` 的 `POST /v1/accounts/{account}/fx-conversions[/confirm]` | `ibkr_agent -> IbkrClientPortalFxProvider.submit/confirm` | 向 IBKR Client Portal Gateway 发订单或确认 POST | connector 本身无数据库；上游券商状态变化 | internal token、account allowlist、gateway URL/session | `test_ibkr_connector.py`、`test_compose_config.sh` | CONDITIONAL_EXTERNAL_WRITE | 删除候选 |
| LEG-PATH-018 | IBKR 上游真实写 | `IbkrClientPortalFxProvider.submit/confirm` | `UrlLibIbkrJsonTransport.request_json -> POST /iserver/account/{account}/orders` 或 `POST /iserver/reply/{reply_id}` | IBKR 货币兑换市价单与警告确认 | 无本地表；结果由 LEG-PATH-008/009 持久化 | 已认证 brokerage session、allowed account、currency pair、cash baseline | `test_ibkr_connector.py` | CONDITIONAL_EXTERNAL_WRITE | 删除候选 |
| LEG-PATH-019 | IBKR 账户只读 | connector `GET /v1/accounts/{account}/snapshot` | `IbkrClientPortalSnapshotProvider.get_snapshot -> GET/POST auth status + GET portfolio/orders/trades` | 只读查询 IBKR；账户选择 POST 仅切换 session，不提交订单 | 结果由 LEG-PATH-011/013 写内部表 | `include_brokerage_data`、gateway session、allowlist | `test_ibkr_connector.py` | CONDITIONAL_EXTERNAL_READ | 隔离 |
| LEG-PATH-020 | QMT/PTrade 壳 | `qmt_agent.app`、`ptrade_agent.app` | `create_domestic_connector_app -> UnavailableDomesticSnapshotProvider` | 无；当前 health/snapshot 均失败关闭，且没有订单 endpoint | 无 | provider token/account allowlist；Compose/Docker 未装配两项服务 | `test_broker_connector.py`、`test_broker_admissions.py` | DORMANT_EXTENSION | 删除候选 |
| LEG-PATH-021 | 离线账单与公司行动 | `/api/v1/broker-statement-imports`、IBKR Flex、Futu OpenD preview/import | `broker_statement_imports route -> ibkr_flex/futu_opend_cash_flow parser -> preview/apply` | 无网络；只读取用户上传 XML/CSV | `broker_statement_imports`、`broker_statement_entries`、portfolio/ledger/corporate action facts、审计 | 文件大小/格式/幂等键；无 connector token | `test_ibkr_flex.py`、`test_futu_opend_cash_flow.py`、`settings-center.test.tsx` | OFFLINE_ONLY | 保留 |
| LEG-PATH-022 | Web 股票执行入口 | `/trading/plans`、`/trading/execution` 中 `TradingCenter/TradingExecutionPanel` | `approveOrderPlan/simulateFillOrder/cancelOrder -> /api/v1/orders/*` | 取决于 LEG-PATH-002..004；当前默认真实股票 adapter 不存在 | Web 无表 | 主导航默认可见，无产品边界 feature flag | `trading-center.test.tsx`、`trading-workspace-frame.test.tsx` | DORMANT_EXTENSION | 隔离 |
| LEG-PATH-023 | Web FX 真实写入口 | `/trading/rebalance` 的 FX plan submit/confirm actions | `TradingRebalancePanel -> submitBrokerFxConversionPlan/confirmBrokerFxConversionSubmission -> LEG-PATH-007/009` | 条件满足后触发真实 IBKR FX 写链 | Web 无表 | 无前端 feature flag；后端创建时检查 live 开关 | `trading-rebalance-panel.test.tsx` | CONDITIONAL_EXTERNAL_WRITE | 删除候选 |
| LEG-PATH-024 | Web 凭证与准入入口 | `/settings` 的 `SettingsBrokerCredentialDialog/SettingsBrokerAdmissionDialog` | `lib/api/broker -> LEG-PATH-014/015` | 无直接券商写；可配置券商 secret 与真实准入 | Web 无表 | 设置页默认装配；无产品边界 feature flag | `settings-center.test.tsx` | DEFAULT_INTERNAL_WRITE | 删除候选 |
| LEG-PATH-025 | 交易中心读投影 | `GET /api/v1/trading/overview`、`fetchTradingOverview` | `query_trading_overview -> build_trading_overview` | 无 | 读取 portfolio/order/rebalance/risk/broker 等表 | 路由无条件装配 | `test_trading_api.py`、`trading-center.test.tsx` | READ_ONLY | 迁移 |

说明：LEG-PATH-016 的细分处置是“连接/准入语义删除候选，对账事实迁移”；表格只能使用单一主分类，因此以 `拆分迁移` 的数据表规则进一步约束，路径主分类记为迁移。

### 代码证据索引

调用图中的每条路径至少落入下列一个可点击代码组；行内函数名用于在目标文件内精确定位：

| 调用路径 | 路由/装配 | 应用服务/模型 | 外部或前端边界 |
| --- | --- | --- | --- |
| LEG-PATH-001 证据 | [API 组合根](../../apps/api/app/main.py) | [配置](../../apps/api/app/core/config.py) | [Compose](../../compose.yml) |
| LEG-PATH-002..005、022 | [order routes](../../apps/api/app/api/v1/orders.py) | [order use cases](../../apps/api/app/application/orders.py)、[order service](../../apps/api/app/services/orders.py)、[order models](../../apps/api/app/models/order.py) | [broker protocol](../../apps/api/app/orders/broker.py)、[paper adapter](../../apps/api/app/orders/paper.py)、[Web trading client](../../apps/web/src/lib/api/trading.ts)、[TradingCenter](../../apps/web/src/features/trading/trading-center.tsx) |
| LEG-PATH-006 证据 | [rebalance routes](../../apps/api/app/api/v1/rebalance.py) | [rebalance use cases](../../apps/api/app/application/rebalance.py)、[rebalance service](../../apps/api/app/services/rebalance.py)、[rebalance models](../../apps/api/app/models/rebalance.py) | [Web rebalance client](../../apps/web/src/lib/api/rebalance.ts) |
| LEG-PATH-007..010、023 | [FX routes](../../apps/api/app/api/v1/fx_conversions.py) | [broker FX service](../../apps/api/app/services/broker_fx_conversions.py)、[FX models](../../apps/api/app/models/fx_conversion.py)、[broker tasks](../../apps/api/app/workers/broker_tasks.py) | [FX connector client](../../apps/api/app/orders/fx_connector.py)、[Web FX client](../../apps/web/src/lib/api/fx-conversion.ts)、[Web rebalance panel](../../apps/web/src/features/trading/trading-rebalance-panel.tsx) |
| LEG-PATH-011..013、016 | [broker routes](../../apps/api/app/api/v1/brokers.py) | [broker account service](../../apps/api/app/services/broker_accounts.py)、[broker events](../../apps/api/app/services/broker_events.py)、[reconciliation](../../apps/api/app/services/reconciliation.py)、[broker models](../../apps/api/app/models/broker.py) | [snapshot connector client](../../apps/api/app/orders/connector.py)、[broker worker registry](../../apps/api/app/workers/broker_celery_app.py) |
| LEG-PATH-014、024 | [credential routes](../../apps/api/app/api/v1/brokers.py) | [credential service](../../apps/api/app/services/broker_credentials.py)、[broker vault](../../apps/api/app/security/broker_vault.py) | [Web broker client](../../apps/web/src/lib/api/broker.ts)、[credential dialog](../../apps/web/src/features/settings/settings-broker-credential-dialog.tsx) |
| LEG-PATH-015 证据 | [admission routes](../../apps/api/app/api/v1/brokers.py) | [admission service](../../apps/api/app/services/broker_admissions.py) | [admission dialog](../../apps/web/src/features/settings/settings-broker-admission-dialog.tsx) |
| LEG-PATH-017..019 | [IBKR agent](../../apps/api/app/connectors/ibkr_agent.py) | [IBKR Client Portal provider](../../apps/api/app/connectors/ibkr_client_portal.py) | [IBKR Docker target](../../infra/docker/api.Dockerfile)、[development profile](../../compose.development.yml) |
| LEG-PATH-020 证据 | [domestic connector shell](../../apps/api/app/connectors/domestic_agent.py) | [QMT agent](../../apps/api/app/connectors/qmt_agent.py) | [PTrade agent](../../apps/api/app/connectors/ptrade_agent.py) |
| LEG-PATH-021 证据 | [statement routes](../../apps/api/app/api/v1/broker_statement_imports.py) | [statement service](../../apps/api/app/services/broker_statement_imports.py)、[statement models](../../apps/api/app/models/broker_statement.py) | [IBKR Flex parser](../../apps/api/app/connectors/ibkr_flex.py)、[Futu OpenD parser](../../apps/api/app/connectors/futu_opend_cash_flow.py) |
| LEG-PATH-025 证据 | [trading route](../../apps/api/app/api/v1/trading.py) | [trading projection](../../apps/api/app/services/trading.py) | [Web trading client](../../apps/web/src/lib/api/trading.ts) |

## 4. 数据保留、迁移与删除边界

| ID | 数据组 | 当前模型/表 | 可保留事实 | 当前写入口与风险 | 处置 | 后续边界 |
| --- | --- | --- | --- | --- | --- | --- |
| LEG-DATA-001 | 券商凭证 | `BrokerCredential` / `broker_credentials` | 无目标产品事实；仅迁移审计元数据，不迁移 secret | credential API 可写、重包裹、解密；master keys 位于运行配置 | 删除候选 | T05 先停写和移除密钥装配；T06 统计 active/revoked 行、备份与审计需求后单独申请安全销毁批准 |
| LEG-DATA-002 | 券商连接、绑定与准入 | `BrokerConnection`、`BrokerAccountBinding`、`BrokerSafetySwitch`、`BrokerShadowObservation`、`BrokerLiveAdmission` | 外部账户标识、历史观察与阻断审计可转为导入来源/对账证据 | webhook、bindings、admission 与 safety API 可写，并为 FX/订单安全门提供授权 | 拆分迁移 | 迁移历史证据；连接登录、live admission 和执行授权字段进入删除候选，不作为通用 Connection 基础 |
| LEG-DATA-003 | 订单与成交 | `OrderPlan`、`Order`、`Trade`、`BrokerOrderEvent` / `order_plans`、`orders`、`trades`、`broker_order_events` | 已发生外部成交、费用、时间、来源事件和审计 | approve/cancel/simulate/webhook/人工事件均可写，OrderPlan 继续导向提交抽象 | 拆分迁移 | 建议迁移为 Decision/AdjustmentProposal；已发生订单/成交迁移为只读 ExternalTradeFact；模拟结果与真实事实分区 |
| LEG-DATA-004 | 换汇 | `FxConversionPlan`、`FxConversionExecution`、`FxConversionSubmission`、`FxConversionBrokerEvent` | 已发生外部换汇、费用、settled cash 与对账证据 | broker submission 状态可被默认 Worker 扫描并触发外部写 | 拆分迁移 | 历史 execution/event 迁移；pending/unknown/confirmation 状态先隔离和人工核验；submission 写生命周期进入删除候选 |
| LEG-DATA-005 | 目标与再平衡 | `TargetPortfolio`、`TargetPosition`、`RebalanceProposal`、`RebalanceLeg`、`RebalanceFxRequirement`、`RebalanceAdjustment` | 目标、建议、理由、风险/成本证据和人工审批 | convert 会创建 `OrderPlan`；FX requirement 可进入真实 broker plan | 迁移 | P05-G03 改为不依赖订单的 AdjustmentProposal，保留确定性计算和人工决定证据 |
| LEG-DATA-006 | 对账 | `ReconciliationRun`、`ReconciliationIssue` / `reconciliation_runs`、`reconciliation_issues` | 差异、来源时间、解决动作和审计 | snapshot webhook/主动补拉写入；当前与 BrokerBinding 耦合 | 迁移 | 迁移到外部事实导入后的确定性对账；去除实时连接与调度依赖 |
| LEG-DATA-007 | 离线券商文件 | `BrokerStatementImport`、`BrokerStatementEntry` / `broker_statement_imports`、`broker_statement_entries` | 文件 hash、来源行、预览、应用/拒绝、成交/现金/公司行动事实 | 用户上传文件后写内部事实；无网络和券商凭证 | 保留 | P02-G02/P05-G05 迁往“数据导入/组合外部事实”入口并保持幂等、预览、审计和只读来源证据 |

### 待迁移状态的特别规则

- `fx_conversion_submissions.status` 为 `pending_submission`、`submission_unknown`、`confirmation_pending`、`submitted` 或 `awaiting_settlement` 时，不得直接删除或批量改状态；它们可能对应已发但结果未知的真实券商订单。
- `orders` 中非 `simulated/paper` 且具有 `broker_order_id` 的记录不得作为“遗留代码”直接删除；必须先与只读外部账单/成交事实核对。
- encrypted broker secret 不得复制到新 Connection 模型。T06 必须分别统计 active/revoked 行、密钥版本、最后使用时间和审计保留要求，删除动作单独授权。
- `BrokerStatementImport/Entry`、已发生 `Trade`、broker event、FX execution、reconciliation 和公司行动来源不是外部执行能力；T04/T05 的禁用不得破坏其只读查看与离线导入。

## 5. 配置、调度与入口清单

| ID | 配置/入口 | 位置 | 当前默认 | 能力与风险 | 验证证据 | 后续任务 |
| --- | --- | --- | --- | --- | --- | --- |
| LEG-CONFIG-001 | live 总开关 | `apps/api/app/core/config.py` | 旧环境变量被忽略，属性恒为 false | 无法从环境重新开启；旧服务源码仅供审计 | 配置测试与执行边界门禁 | P00-G02-T05 DONE |
| LEG-CONFIG-002 | connector endpoint/token | `apps/api/app/core/config.py` | 属性恒为空映射，env/Compose/examples 均不装配 | 旧 connector 源码无法取得 endpoint/token | 配置、Compose 与 CLI 测试 | P00-G02-T05 DONE |
| LEG-CONFIG-003 | broker webhook secret | `apps/api/app/core/config.py` | 属性恒为空且 brokers router 未装配 | 实时 webhook 公开 API 不可达 | OpenAPI 与 route 测试 | P00-G02-T05 DONE |
| LEG-CONFIG-004 | credential master keys | `apps/api/app/core/config.py` | 属性恒为空，公开凭证 API 不可达 | 旧 encrypted secret 未删除；T06 仅将其列为需单独授权的销毁候选 | 配置/API 测试与最终处置校验 | P00-G02-T05/T06 DONE |
| LEG-CONFIG-005 | broker 队列与节拍 | `workers/broker_celery_app.py`、`broker_tasks.py` | registry 与 beat schedule 为空；旧函数失败关闭 | 不会自动扫描或提交 FX | Celery registry 与源码门禁 | P00-G02-T05 DONE |
| LEG-CONFIG-006 | 基础 Compose 服务 | `compose.yml` | `broker-worker`、`broker-scheduler` 已移除 | 四环境默认拓扑不含 broker 进程 | 四环境 Compose config | P00-G02-T05 DONE |
| LEG-CONFIG-007 | IBKR connector image | `infra/docker/api.Dockerfile`、`compose.development.yml` | Docker target 与 development profile 服务均移除 | 默认与显式 `ibkr` profile 均不能启动该 target | Compose config 测试 | P00-G02-T05 DONE |
| LEG-CONFIG-008 | WealthOS CLI | `scripts/wealth-os` | 不再识别 broker live 配置或 ping broker-worker | CLI 不再固化旧拓扑 | CLI 测试 | P00-G02-T05 DONE |
| LEG-CONFIG-009 | Web 导航与生产工作区 | `main-navigation.ts`、`wealth-os-*-center.tsx` | 当前壳层直接消费最终 registry；量化/任务保持 planned，组合、持仓、建议、风险、历史与内部账户继续只读或内部受控 | 不渲染订单计划/执行、FX submit/confirm、凭证或准入动作；不恢复旧一级项或 alias | 287 项当前 Web 测试、build、执行边界门禁与 T07 Chrome 宽窄屏验收 | P00-G02-T05 DONE，P01-G01-T07 复核 |
| LEG-CONFIG-010 | 架构/部署测试与执行边界门禁 | `test_product_boundary_architecture.py`、`test_compose_config.sh`、执行边界 allowlist | 当前 65 个 surface 明确归类；生产 broker registry/Compose/settings 均为空 | 新增或重装配仍失败关闭；旧外部写源码只允许减少 | 定向测试、受控注入与来源快照 LEG-SRC-004 | P00-G02-T05 DONE；P01-G01-T01 复核兼容 alias |

## 6. 当前环境的安全观察

本次只读取配置的“是否存在/是否为空”状态，不输出 secret 值：

- 工作区只发现实际 `.env.development`；其中 `BROKER_LIVE_TRADING_ENABLED=false`，未定义 connector endpoint/token、webhook secret、IBKR token/account allowlist 或 broker credential master key。
- 四份 `.env.*.example`、Compose 和 CLI 已不再公开 broker live、connector/token、webhook 或 master key 配置。
- `.github/` 未发现 broker Worker、scheduler、connector 或 `BROKER_*` 的独立 CI 装配；相关部署断言目前位于脚本测试。
- 这只能证明当前工作区未显式配置写凭证，不能证明部署环境、数据库 active submission 或外部 IBKR Gateway 不存在。
- `docker compose ... ps` 无法连接 `/Users/dengcy/.docker/run/docker.sock`，所以本次不能核验正在运行的容器和数据库中的 pending/unknown 记录。该限制不改变静态生产装配已关闭的结论；T06 前仍应在用户授权的目标环境执行只读运行状态与行数核验。

本次没有发现可安全报告为“当前有效”的 endpoint/token，也没有调用任何 connector 或外部券商。静态遗留 connector/service 源码仍存在，但 brokers router、FX submit/confirm、转单 route、Celery registry、Compose 服务与 IBKR Docker target 已退出生产装配。

## 7. 来源覆盖快照

快照 SHA-256 对每组按相对路径排序，并串联“路径、文件内容 SHA-256”计算。任何相关源码新增、删除或内容漂移都会要求重新审计，而不是让清单静默过期。

| ID | 范围 | 文件数 | 聚合 SHA-256 | 覆盖方法 |
| --- | --- | --- | --- | --- |
| LEG-SRC-001 | API 生产装配、路由、模型、应用服务、connector、order adapter、Worker/Scheduler | 30 | `0537014692f67b44a2045999f7ed813b9402a7d7e6223a782f16f79591471618` | 显式生产入口加 broker/order/FX/rebalance/live/credential/IBKR/QMT/PTrade/Futu 签名扫描；T07 后真实 connector、PaperBroker、凭证/准入服务和 broker Worker 必须物理不存在；P01-G01-T06 从设置聚合移除 broker 状态依赖，P01-G02-T03 从 API 组合根删除无关的旧 Workflow router，未扩大外部执行边界 |
| LEG-SRC-002 | Web 生产页面、导航、trading/settings feature、API client 与类型 | 6 | `9660b20b5dd51bdce3a20b9f63b8caf9988531faf1a724125c3baef13807009a` | 显式入口加 broker/order/trading/rebalance/FX/credential/admission 路由和调用签名扫描；真实 connector 写 client、credential/live-admission UI 和旧中心必须物理不存在。P01-G01-T03 新建 `/home` 并删除 `/dashboard`；T04 删除旧 Workflow 产品面；T05 删除订单/执行面；T06 删除 `/brokers` redirect 并移除 broker 状态；T07 切换最终一级导航并删除学习聚合页 |
| LEG-SRC-003 | 四环境 env examples、Compose、API Dockerfile、WealthOS CLI/脚本与 CI | 11 | `86026579a535c540185aa5241816b0b0d013c7832974f35aea9e7a958f08af26` | 固定核心装配，并扫描 `scripts/` 与 `.github/` 的 broker/connector/runtime 签名；不读取或固化本地 secret 文件内容；G03-T02..T06 与 G04-T01/T02 复核统一 verify 仅新增离线导入、研究、量化、手工执行/对账、页面状态和工程基线门禁，并将历史数据清单 Docker COPY 改向只读 archive；G04-T03 让 API test target 复制经 `.dockerignore` 过滤的完整仓库上下文；G04-T04 将统一 verify 的静态契约收口到 fail-closed CI policy，并把 test JWT 更新为 32 字符测试值，不恢复 broker 运行装配或连接真实外部系统 |
| LEG-SRC-004 | API/Web/脚本相关测试、broker fixtures 与执行边界 allowlist | 44 | `aadae9336f2277365670b5ed4490f3da702b038fa46d1487eec362c8d14c73fc` | 文件名含 broker/order/rebalance/fx/trading/IBKR/Futu/compose，加两份架构边界测试和执行边界 allowlist；T07 删除真实 connector、PaperBroker、凭证/准入及旧中心专属测试，并保留离线 parser、历史事实和边界负向测试。P01-G01-T05 删除旧计划/模拟执行 UI 测试，边界 allowlist 同步移除已消失的 mutation 与 `/trading/records` 导航 surface |
| LEG-SRC-005 | order、broker、rebalance、FX、statement 相关 Alembic 迁移 | 19 | `5f585089428de7d1e2d26f0cfa258017239401657b3177455380f81df0b1d8cc` | 稳定迁移文件名签名扫描，只用于数据处置覆盖，不执行迁移 |

自动校验入口为 `python3 scripts/verify_wealth_os_legacy_execution_inventory.py`，并接入统一 `./scripts/wealth-os test verify`。校验器固定验证旧外部写源码仍可供最终处置审计，同时生产 routes、Celery registry、Compose、Docker target、CLI、四环境 examples 与 Web 工作区保持不可达。

## 8. T04/T05/T06 交接

### P00-G02-T04

- 状态：`DONE（2026-08-11）`。固定清单见[执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)，校验入口为 `python3 scripts/verify_wealth_os_execution_boundaries.py`，并已接入统一 verify。
- 门禁按 12 类扫描生产装配、API mutation、外部 HTTP 写、adapter 定义/调用/默认选择、Celery registry、Compose 服务/profile、公开配置、Web mutation/navigation 和 broker SDK import；当前 138 个 surface 均精确归类，不按整个 broker 文件放行。
- `LEGACY_FROZEN` 只允许在 T05 中减少，任何新增或重新启用都会以中文失败；离线事实、模拟、只读投影和内部决策项必须精确保持，消失时要求先更新迁移设计。
- 17 项定向测试覆盖 12 类受控未登记注入、冻结项缩减、合法项漂移，以及路由装饰器、`request(method=...)`、`.post(...)`、Celery task name、Compose profile 和 Web mutation 的源码语义识别；测试补获了 `ibkr_agent.py` 原有两处直接 POST 并纳入冻结清单。
- 本切片只建立失败关闭的扩张门禁；T05 已将当时冻结的生产可达面从默认装配中关闭。

### P00-G02-T05

- 状态：`DONE（2026-08-11）`。已同时关闭 LEG-PATH-007..009、014、015、017、018、023、024 的 UI、公开 API、scheduler registry、Worker、Compose、Docker target 和默认配置。
- LEG-PATH-002/003/006/011/016/019/020/022 已退出生产入口或被限定为 simulated/sandbox、内部建议、离线事实与只读历史；旧源码保留到 T06，不代表可达能力。
- T05 当时的只读前置核验未发现 connector/token、broker credential 或在途本地订单；本地 SQLite 无 FX submission 表且 orders/broker_credentials 行数为 0。T06 随后启动 Docker daemon，确认当前 Compose 无容器，并将另一个已停止旧项目的数据卷保持隔离待授权核验。

### P00-G02-T06

- [最终处置清单](wealth-os-legacy-execution-disposition.md)和对应 JSON 已按 LEG-DATA-001..007 覆盖 26 张表、13 条状态规则、ORM 外键、保留期、备份、迁移、回滚与销毁授权。
- 当前 Compose 无容器；本地 SQLite 只读审计发现 26 张跟踪表中存在 18 张、共 0 行。另一个已停止旧项目的 PostgreSQL 数据卷保持隔离，未启动或读取，不能用 SQLite 零行代替其结论。
- `scripts/verify_wealth_os_legacy_execution_disposition.py` 已接入统一 verify；`scripts/audit_wealth_os_legacy_execution_data.py` 只输出计数、状态和密钥版本，不输出 secret 或原始 payload。
- T06 没有执行任何销毁。用户现已批准新任务 T07 精确删除 PaperBroker 与真实 connector 源码/装配/配置/专属测试；离线 parser 与合法事实保留。若精确清单触及表、secret 或 volume，零行/无引用和 T05 备份恢复门禁必须通过，非零即停止。

### P00-G02-T07

- 状态：`DONE（2026-08-12）`。执行入口为 CARD-26，用户决策为 `DEC-20260812-03`。
- 已由现有 25 条调用路径和 28 个源码处置项解析精确边界并删除 21 个生产源码文件、9 个 connector/Paper 专属 API 测试和 7 个遗留 Web connector/中心文件；未按 `broker` 名称批量删除。
- PaperBroker、外部 adapter 协议/注入、真实 HTTP transport、credential/live-admission UI/client、broker Worker/beat 和公开配置已物理移除；订单批准输入只接受 `simulated/sandbox`。
- IBKR Flex、Futu 离线文件解析、broker statement、手工外部事实、对账、成交/费用/公司行动继续保持受保护，不属于真实 connector 删除范围。
- 当前 SQLite 只读审计相关表均为零行；T07 没有删除表、字段、secret、备份或 Docker volume。执行边界门禁及完整 Docker full 已通过。
