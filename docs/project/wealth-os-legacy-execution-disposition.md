# WealthOS 遗留执行与数据最终处置清单

> 状态：当前数据处置约束；历史外部执行源码删除已验证
> 最后核验：2026-08-20
> 机器可读清单：`docs/project/wealth-os-legacy-execution-disposition.json`

## 1. 结论与边界

本清单把 25 张券商、订单、换汇、调仓和核对相关表逐表归入四类：`KEEP` 8 张、`ISOLATE` 1 张、`MIGRATE` 14 张、`DELETE_CANDIDATE` 2 张；同时分类 28 个遗留读写/展示源码路径。分类是后续迁移工作的输入，不代表已执行迁移或删除。

- `KEEP`：财富工作流仍需要的不可变事实、决策证据和离线导入 lineage，保持可读、可审计。
- `ISOLATE`：仍可能含活动状态或外部副作用线索的数据，先冻结写入并与主工作流隔离。
- `MIGRATE`：迁入只读外部事实、人工调整建议或审计事实模型；不得恢复券商提交能力。
- `DELETE_CANDIDATE`：仅代表候选；PaperBroker 与真实 connector 源码不属于产品且不得恢复。任何表、secret 或 volume 仍须满足零行/无引用、备份恢复和精确目标门禁。

历史清理已经按用户决策删除 PaperBroker 与真实 connector，但没有启动或调用 connector，也没有读取或输出 secret、token、加密引用和券商原始敏感 payload。历史成交、费用、公司行动、离线对账单及核对证据永远不作为删除候选。

## 2. 运行时核验与已执行卷处置

2026-08-11 的初始 SQLite 核验只证明当时本地文件中的跟踪表为零，不能代表旧 Docker 数据卷。
2026-08-20 已按明确删除授权完成独立 Docker 审计与处置：

- 精确核验 8 个旧卷，均带 `wealth-quant-development` 或 `wealth-quant` Compose 标签，且没有运行中或
  已停止容器引用；当前 `wealth-os-development_wealth_quant_runtime_data` 明确排除并保持存在。
- 开发 PostgreSQL 副本包含 PG17 主库、137 张用户表、约 2,979 行和 Alembic
  `20260801_0115`；另 3 个研究数据库没有用户表。更早的 PostgreSQL 主库没有用户表。
- 开发 Redis RDB 校验有效，包含 5 个无过期键；更早的 Redis RDB 有效且包含 0 个键。artifact 卷
  包含 110 个 manifest、分区和研究结果文件；venv、Next 与 node_modules 三个卷仅含可重建依赖/缓存。
- 删除前已把两个 PostgreSQL、两个 Redis 和一个 artifact 卷只读归档到
  `/Users/dengcy/Code/wealth-atlas/.backups/wealth-quant-volume-retirement-20260820`，并逐项通过
  gzip/tar 与 SHA-256 校验；缓存卷按设计不归档。
- 8 个旧卷随后按完整名称删除，反查剩余为 0；未执行 `docker volume prune`。当前 WealthOS API、
  PostgreSQL、Redis 与 Web 健康，临时 PostgreSQL 审计容器和卷均已清理。

上述卷处置只关闭已核验的旧本地 Docker 载荷，不改变下文对历史业务表、secret、外部事实和保留期的
约束。2026-08-11 的 SQLite 文件仍可作为当时证据读取：

- `apps/api/wealth_quant.db` 曾以 SQLite `mode=ro` 打开；25 张跟踪表中存在 17 张，共 0 行；非
  `simulated` 活动订单、危险 FX submission 均为 0 行。
- SQLite 当时未包含全部较新 FX submission 与 broker statement 表；表缺失只表示 schema 未落地。

只读审计命令：

```bash
python3 scripts/audit_wealth_os_legacy_execution_data.py \
  --database apps/api/wealth_quant.db
```

## 3. 逐表处置

| 表 | 默认处置 | 保留策略 | 目标/说明 |
| --- | --- | --- | --- |
| `broker_credentials` | `DELETE_CANDIDATE` | `RET-SECRET` | 仅迁移 credential id、key name、status、版本和时间等元数据；不迁移 secret 引用或提示。 |
| `broker_connections` | `MIGRATE` | `RET-CONTROL-7Y` | 转为只读 `ExternalFactSource`，保留来源类型、显示名和历史状态。 |
| `broker_account_bindings` | `MIGRATE` | `RET-CONTROL-7Y` | 转为 `ExternalAccountReference`，保留外部账户标识、来源和快照时间。 |
| `broker_safety_switches` | `MIGRATE` | `RET-CONTROL-7Y` | 转为 `ControlAuditFact`，保留阻断原因、作用域和生效区间。 |
| `broker_shadow_observations` | `MIGRATE` | `RET-CONTROL-7Y` | 转为 `ReconciliationObservationFact`，保留覆盖率、问题数量和来源时间。 |
| `broker_live_admissions` | `DELETE_CANDIDATE` | `RET-CONTROL-7Y` | 先把批准/撤销主体、理由、时间和版本迁入 `ControlAuditFact`。 |
| `order_plans` | `MIGRATE` | `RET-DECISION-7Y` | 转为 `Decision/AdjustmentProposal`，保留意图、证据、理由和人工决定。 |
| `orders` | `MIGRATE` | `RET-FACT-7Y` | 非 simulated 转为只读 `ExternalOrderFact`；simulated 留在隔离 simulation 分区。 |
| `trades` | `KEEP` | `RET-FACT-7Y` | 保持成交事实，后续明确区分外部成交与模拟成交。 |
| `broker_order_events` | `MIGRATE` | `RET-FACT-7Y` | 转为 `ExternalOrderEventFact`，保留 hash、原始回报、费用、税和应用状态。 |
| `fx_conversion_plans` | `MIGRATE` | `RET-DECISION-7Y` | 转为 `ManualCashAdjustment/Decision`，不保留券商提交生命周期。 |
| `fx_conversion_executions` | `KEEP` | `RET-FACT-7Y` | 保留已结算换汇事实，并与双币种 `CashMovement` 核对。 |
| `fx_conversion_submissions` | `ISOLATE` | `RET-QUARANTINE` | 终态并核对后迁移外部引用和时间线；submission 本体才可转为删除候选。 |
| `fx_conversion_broker_events` | `MIGRATE` | `RET-FACT-7Y` | 转为 `ExternalFxEventFact`，保留 hash、外部引用、金额、费用和发生时间。 |
| `target_portfolios` | `KEEP` | `RET-DECISION-7Y` | 保持版本化目标组合事实。 |
| `target_positions` | `KEEP` | `RET-DECISION-7Y` | 保持目标权重与理由事实。 |
| `target_position_factor_exposures` | `KEEP` | `RET-DECISION-7Y` | 保持目标组合因子证据及 snapshot/release/receipt 引用。 |
| `rebalance_proposals` | `MIGRATE` | `RET-DECISION-7Y` | 转为 `AdjustmentProposal`，保留输入、成本、风险和人工审阅证据。 |
| `rebalance_legs` | `MIGRATE` | `RET-DECISION-7Y` | 转为 `AdjustmentProposalLine`，保留建议数量、成本、约束和理由。 |
| `rebalance_fx_requirements` | `MIGRATE` | `RET-DECISION-7Y` | 转为 `ManualCashAdjustmentRequirement`，只能生成外部手工行动。 |
| `rebalance_adjustments` | `KEEP` | `RET-DECISION-7Y` | 保持不可变人工调整版本。 |
| `reconciliation_runs` | `MIGRATE` | `RET-FACT-7Y` | 转为 `ExternalFactReconciliationRun`，来源改为离线导入或人工事实。 |
| `reconciliation_issues` | `MIGRATE` | `RET-FACT-7Y` | 转为 `ExternalFactReconciliationIssue`，保留差异、严重性、解决说明和阻断历史。 |
| `broker_statement_imports` | `KEEP` | `RET-IMPORT-7Y` | 保持文件 hash、预览、显式应用和审计，迁入数据导入入口。 |
| `broker_statement_entries` | `KEEP` | `RET-IMPORT-7Y` | 保持不可变来源行和 materialization lineage。 |

七年是产品默认保留下限，不替代税务、监管、诉讼保全或用户所在地的更长法定期限；更长要求优先。

## 4. 源码处置

源码与数据分开处置；connector 源码无需等待历史数据迁移，数据销毁条件不因此放宽。28 个读写/展示路径（含两条真实 FX connector）已明确分类：

- `ISOLATE`：`apps/api/app/connectors/ibkr_agent.py`、`apps/api/app/orders/fx_connector.py`、`apps/api/app/services/broker_fx_conversions.py`、`apps/api/app/workers/broker_tasks.py`。这些文件只供解释历史状态和迁移审计，永久不得重新装配。
- `DELETE_CANDIDATE`：`apps/api/app/api/v1/brokers.py`、`apps/api/app/services/broker_credentials.py`、`apps/api/app/services/broker_admissions.py`。先迁移合法核对/审计事实，再对精确源码单独申请删除。
- `MIGRATE`：`apps/api/app/services/broker_accounts.py`、`apps/api/app/services/broker_safety.py`、`apps/api/app/api/v1/orders.py`、`apps/api/app/application/orders.py`、`apps/api/app/services/orders.py`、`apps/api/app/services/broker_events.py`、`apps/api/app/api/v1/fx_conversions.py`、`apps/api/app/services/fx_conversions.py`、`apps/api/app/api/v1/rebalance.py`、`apps/api/app/services/rebalance.py`、`apps/api/app/services/reconciliation.py`、`apps/api/app/application/settings_overview.py`、`apps/web/src/features/settings/wealth-os-settings-center.tsx`。目标是只读外部事实、模拟隔离、人工建议和通用 Connection，不能恢复外部写入。
- `KEEP`：`apps/api/app/api/v1/broker_statement_imports.py`、`apps/api/app/services/broker_statement_imports.py`、`apps/api/app/services/corporate_actions.py`、`apps/api/app/services/trading.py`、`apps/api/app/services/reviews.py`、`apps/web/src/features/trading/wealth-os-trading-center.tsx`、`apps/web/src/features/review/review-center.tsx`、`apps/web/src/features/trading/trading-records-panel.tsx`。这些是合法的离线导入、历史事实、复盘或安全只读工作台。

## 5. 状态级覆盖

表级分类不能覆盖活动状态，迁移前必须再次执行状态审计：

- active credential、live admission、非 simulated 活动订单以及 `pending_submission`、`submission_unknown`、`confirmation_pending`、`submitted`、`awaiting_settlement`、`confirmation_required`、`reconciliation_required`、`failed` 的 FX submission 一律隔离。
- 非 simulated 终态订单只有在成交、费用、税、公司行动和对账单交叉核对后才能迁移为只读外部事实。
- simulated 订单和交易只可进入明确的 simulation 分区，不得与真实外部事实混用。
- `settled` FX 记录仍需核对金额、费用、外部引用、事件 hash 和现金流水；`failed` 在解决歧义并完成核对前仍按危险状态处理。
- 未闭合的 `reconciliation_runs` 或 `reconciliation_issues` 必须保持可见并阻断销毁；已闭合记录仍需按审计事实保留。

## 6. 外键与迁移顺序

迁移按“父记录先落目标、子记录随后、核对最后”的顺序进行，销毁候选则反向处理：

1. 先冻结所有遗留写路径并导出只读计数、状态分布、主键范围和内容 hash。
2. 迁移 `broker_connections` / account references，再迁移控制审计记录；credential 仅输出非敏感元数据。
3. 迁移计划、订单、事件、成交和 lot allocation，并核对费用、税及现金/持仓事实。
4. 迁移 FX plan、submission 时间线、broker event 和 execution，并核对双币种现金流水。
5. 迁移调仓决策证据、核对运行与问题，保持所有 lineage。
6. 迁移离线对账单 import/entry，并对 materialization 结果做逐项核对。

以下依赖被列为硬保护边界：`audit_logs`、`cash_movements`、`positions`、`position_lots`、`trade_lot_allocations`、`corporate_action_entitlements`、`corporate_action_ledger_events`、`corporate_action_lot_allocations`、`corporate_action_broker_settlements`。任何删除计划都必须证明没有破坏这些事实或引用。

## 7. 备份、回滚和销毁授权

迁移前需要不可变备份、schema 版本、行数、主键范围、内容 hash、生成时间和操作者信息。credential 备份只允许保存非敏感元数据；secret 密文或引用必须留在受控密钥系统中，不能进入普通迁移包。

回滚通过停用新读模型、恢复迁移前快照或重放不可变导入包完成；不得通过重新启用券商 worker、scheduler、真实订单或真实换汇提交恢复旧能力。

数据库对象、secret 和 volume 没有自动删除路径。PaperBroker 与真实 connector 源码按当前产品边界处置；若精确范围包含数据库对象、secret 或 volume，仍只有同时满足以下条件才可执行：

1. 遗留写路径保持冻结，危险活动状态为零。
2. 所有迁移对象完成逐表计数、主键范围、hash 和业务事实核对。
3. 不可变备份经过恢复演练。
4. 法定/税务/诉讼保全和保留期检查通过。
5. 观察期结束且没有未解决的 reconciliation issue。
6. 删除目标明确到文件、symbol、表、字段、secret key version 或精确 volume；数据、secret 或 volume 发现非零内容或受保护引用时必须停止。

## 8. 自动校验

```bash
python3 scripts/verify_wealth_os_legacy_execution_disposition.py
python3 scripts/audit_wealth_os_legacy_execution_data.py \
  --database apps/api/wealth_quant.db --json
```

第一个命令校验 25 张表的分类、状态规则、外键、保留/备份/回滚策略、受保护依赖和来源模型快照；第二个命令仅做 SQLite 只读计数与风险状态汇总，输出中禁止出现 secret 字段或原始 payload。
