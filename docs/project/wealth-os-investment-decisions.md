# OS-P07-S10 正式人工决定

从「调整建议」进入「决定记录」，选择本人的账户和固定建议。预览会列出候选、当前适用状态、固定估值与风险、换手约束和成本证据。可附本人的获批研究结论版本及正反证据，也可引用有访问权的固定因子、策略或回测运行。缺少可接受候选时，仍可照实记录拒绝或推迟及原因。

确认时携带预览摘要，并重新核对账户归属、风险适用性、候选阈值和所选来源。独立量化引用沿用 ProgramRun 授权及唯一 Gateway 的公共结果 reader 验真。确认冻结证据、候选键、人工理由、操作者和时点。重复提交同一内容回读原决定。账本、来源证据或结果变化时，须重新预览。

同一建议同一时刻只有一个当前决定。用户可填写理由撤回，或发起取代并确认一条新决定。取代与原决定的状态变更在同一事务记录。历史证据、理由和备选方案可以回读。原来源变化时，另行通过来源链接核对当前状态。

| 对象 | 写入责任 |
| --- | --- |
| 研究结论、固定估值、量化制品和风险 | 回读原 owner 的权威记录，沿用既有 Gateway 和平台 Worker。 |
| `Decision` 和冻结证据 | WealthOS `investment_decisions` 及 `/api/v1/investment-decisions`，持久化迁移 `0155`。 |
| 外部事实与真实账本 | 继续由账单、确认和冲销流程管理。人工确认只登记业务决定及审计。 |

## 验收与复验

本轮使用相邻 WealthQuant editable 源码与冻结开发锁。后端覆盖预览与确认之间的变化、不可行候选、只读与跨账号、重复确认、取代、撤回和账本冲销。Chrome 以 1440 × 900 和 390 × 844 验证空态、键盘操作、确认、取代、撤回、跨账号隔离和一次 503 后恢复。P04 固定策略在当前源码与开发锁下经同一平台 Worker 重跑，策略摘要与 P04 一致。实际确认读取并校验了该运行的原生制品。

PostgreSQL 留下两条确认、一条取代和一条撤回审计。生成决定期间没有新增 ProgramRun、订单、成交或资金流水。研究来源失效和合成账单冲销后，已冻结的证据仍可回读。最终 API 重启后，原请求编号仍可回读同一决定。[运行证据](evidence/os-p07-s10/runtime-evidence.json) · [桌面历史](evidence/os-p07-s10/desktop-frozen-history.png) · [窄屏撤回](evidence/os-p07-s10/mobile-withdrawn.png) · [验收清单](wealth-os-investment-decisions-evidence.json)

在根目录执行 `./scripts/wealth-os-ci development` 检查源码装配，然后在 `apps/api` 用 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_investment_decisions.py tests/test_research_synthesis.py tests/test_adjustment_proposals.py tests/test_migrations.py` 重跑定向用例。失败时核对当前权限、预览摘要和原生制品可读性。生产 wheel、真实客户账本和结果核验流程留待对应轮次验收。

## S11 输入

消费决定 ID、冻结证据摘要、方案键、确认时点、生命周期及前后版本 ID。外部核验从已发生事实和确认/冲销回执开始，记录实际结果、差异及复盘过程，保留原决定快照。
