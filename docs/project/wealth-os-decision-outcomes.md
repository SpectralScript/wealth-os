# OS-P07-S11 结果核验与复盘

从「决定记录」进入「决定复盘」，选择本人真实账户和正式决定。已执行结果逐行关联已发生的成交，固定账单摘要、原始行、成交时点、确认回执及原决定证据摘要。只有原决定确认后已发生且所属账单仍有效的成交可关联。决定取代或撤回后才发生的成交按偏差记录。

人工可记录全部完成、部分完成、未执行或存在偏差。部分完成与偏差须填写差异和原因。复盘保存核验依据、结论、改进行动、责任人和可选期限。每条确认成交同时只有一个当前核验归属。修正采用追加复核，释放旧版本的当前归属并保留冻结证据。账单冲销后，历史页提示来源失效，原核验仍可逐项回读。

## 量化归因与账本边界

- 选择所关联确认回执的执行后估值，可并列核对冻结目标和实际权重。资产、现金和权重均来自原固定结果。
- 附上获授权的固定价格指数后，通过 S07 的业务服务及唯一 QuantGateway 调用 WealthQuant 公共区间绩效。仅对原决定估值至执行后估值间的一份连续确认账单计算组合层级指标。该结果显示修正迪茨、价格基准和金额分项。
- 区间、基准或量化依赖不可用时，预览保留原因和可核对事实，可继续保存人工复盘。
- 迁移 `0156` 保存 `DecisionOutcome`、归属关系和审计。平台复用上游 Worker 产出的风险与建议，人工核验只追加核验及复盘记录。账本写入仍由外部事实确认和冲销负责。

## 验证

开发使用相邻 WealthQuant editable 源码和冻结锁。复验先执行 `./scripts/wealth-os-ci development`，然后在 `apps/api` 运行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_decision_outcomes.py tests/test_investment_decisions.py tests/test_external_facts.py tests/test_portfolio_performance.py tests/test_migrations.py`。预期账单归属和时间范围校验、复核幂等、冲销后历史、权限及同一 Gateway 的归因结果均通过。失败时先核对决定摘要、确认回执、归属、估值和固定基准版本。

Chrome 使用合成 CNY 账户与受控历史时点，在 1440 × 900 和 390 × 844 验证部分完成、归因、改进行动、一次 503 后恢复、冲销后追加未执行复核及历史回链。冻结归因与 S07 公开入口逐字段一致，PostgreSQL 证实核验记录未产生新的资金流水、外部订单或 ProgramRun。 [运行证据](evidence/os-p07-s11/runtime-evidence.json) · [桌面归因](evidence/os-p07-s11/desktop-attribution.png) · [移动冲销提示](evidence/os-p07-s11/mobile-reversed.png) · [验收清单](wealth-os-decision-outcomes-evidence.json)

生产 wheel、真实客户账单、跨币种、任意多账单区间归因及改进行动的任务调度按各自边界另行验收。

## S12 输入

可使用正式决定 ID、核验 ID、版本链、冻结证据摘要、已确认成交及冲销回执、复盘行动和可选区间归因。S12 以代表性账本复验研究、组合、风险、建议、人工决定、外部事实核验和复盘的一致权限与回链，补覆盖量化失败时的资料回读与人工判断。
