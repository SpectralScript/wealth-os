# WealthOS 决策与复盘代表性样本

类型：产品证据与测试 fixture
状态：当前参考 fixture
最后核验：2026-08-11
计划引用更新：2026-09-12
权威范围：风险、建议、人工决策、外部手工执行、只读事实匹配、对账与复盘的合成验收输入

## 交付结论

[样本目录](../../apps/api/tests/fixtures/wealth_os/decision_review/README.md)提供一套完全合成、
无个人信息、无真实账户/行情、无 broker 凭证、`CC0-1.0` 的端到端事实图谱：

- 只读引用代表性合成组合，并冻结组合 Snapshot、数据 Release、价格/汇率 Snapshot、政策版本和
  规范化 hash；风险快照固定模型、质量、六项指标、一个 warning 与一个 blocking 问题及恢复动作。
- 两份 AdjustmentProposal、四个建议项精确覆盖一个接受、一个推迟和两个拒绝；推迟项关联
  `WAITING_HUMAN` Task，拒绝项保留人工理由，不会被隐藏为程序失败。
- 一份 Decision 经 `draft → in_review → waiting_human → approved`，冻结支持/反对证据、未知项、
  checklist 和人工理由；另一份经相同人工审查后进入 `rejected`，没有 DecisionItem、行动清单或执行。
- 批准 Decision 只生成屏幕/CSV 手工行动清单。唯一 ManualExecutionRecord 由用户记录 WealthOS
  外部执行结果；离线成交文件只读导入，文件 hash 和幂等键冻结，匹配经人工确认后才追加交易事实。
- 第二条外部事实没有唯一 DecisionItem，保留为 `waiting_human/not_applied`，并在对账前阻断；系统
  不静默认定为计划外交易，也不写入组合。
- 主路径对账精确计算数量、成交金额和费用差异；用户接受只读成交证据后才完成对账并触发组合、绩效、
  风险三类重算。原 Decision 不因实际差异而被修改。
- Review 把 knowledge cutoff 固定在原决策时间，用当时可知的组合/风险快照比较计划与实际，记录
  有效做法、费用估计错误、未知项和一个开放改进 Task；后来事实不会用于重写原判断。

六个 Task 同时证明状态分层：三个完成、两个等待人工、一个开放。被拒绝 Decision 的 Task 可以是
`COMPLETED`，但这不表示业务批准；`WAITING_HUMAN` 也不等于 ProgramRun 正在运行。整个样本的
broker API 请求、生成订单、自动批准、自动应用外部事实和后见之明改写计数均为零。

## 当前实现边界

仓库当前已有 `RiskSnapshot`、`RebalanceProposal`、历史 `ReconciliationRun/Issue`、订单/交易记录和
多类 Daily/Trade/Monthly Review，但还没有正式 `Decision`、`DecisionEvidence`、
`ManualExecutionRecord`、`ExternalTradeFact`、统一 `Review`、`AttributionFinding` 或
`ImprovementAction`。历史对账仍绑定 broker/order，不能冒充只读外部事实目标模型。

因此本制品只冻结 `REFERENCE_OS_P04_P05` 参考 fixture（既有固定标记，不映射当前开发阶段），不新增生产 API、数据库迁移、
外部连接、订单、Worker 或前端页面。正式风险、建议、决策、手工事实、
统一复盘与改进行动按[开发计划](wealth-os-development-plan.md)的研究、组合与人工决定轮次实施。本样本不授权恢复任何券商写适配器或真实订单路径。

## 验证

```bash
python3 scripts/verify_wealth_os_decision_review_fixture.py
uv run --project apps/api pytest -q --noconftest \
  apps/api/tests/test_decision_review_fixture.py
```

校验器验证稳定文件 hash、组合/风险规范化 hash、时间点、风险严重度、建议逐项处置、Decision 审计链、
外部手工执行、只读导入与人工匹配、对账差值、重算、当时可知复盘、Task/业务/ProgramRun 分层及零
外部写边界。十四项定向测试覆盖只读重复验证、hash 漂移、刷新 hash 后的语义篡改、等待与拒绝、
人工批准、模糊事实阻断、精确差值、复盘和改进行动。
