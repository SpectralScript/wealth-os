# OS-P04-S04 固定回测

状态：开发源码验收通过

验收日期：2026-11-24

## 运行与归属

在「程序运行」打开本人成功的策略执行，选择「配置固定回测」。页面提交到 `POST /api/v1/program-runs/{run_id}/fixed-backtests`，按原 ProgramRun 幂等规则登记同一请求。发件箱、队列、租约、运行记录、结果修复和审计均沿用平台 Worker。登记、派发、认领和结果接收复核原策略申请和来源权限。回读采用本人运行及原策略来源的读取权限。

宿主冻结原 ProgramRun、原生策略制品引用、技术 Run、记录摘要、所选信号、市场快照、源码环境与公开请求摘要。Worker 在无网络沙箱中只读挂载策略制品目录，经唯一 Gateway 读回 `RunResult`，按相同的 `BacktestRunRequest` 摘要重建回测。策略 Dataset 的固定身份随原生信号保留。模拟行情单独冻结，原 Dataset 行情不会被替换或冒充为合成行情。

WealthQuant 提供 `PortfolioView`、`DeterministicSignalOrderMapper`、按日期和时点选择的公开交易规则、延迟情景、`EventBacktester` 和制品读写。`BacktestResult/v3` 由 `LocalArtifactStore` 保存为 `backtest_report`，保留净值曲线、绩效、成交、账本和事件轨迹。控制台只投影本轮所需的成交、成本、现金、权益和期末持仓。宿主输出预算为 32 KiB，其中原生正文上限为 24 KiB。

## 已验收规格

`synthetic_sse_main_v1` 使用单只沪市主板非风险警示股票，以人民币现金和空仓起步。输入包括一至三个按顺序固定的合成会话、开盘价、收盘价、涨跌停价和成交量。提交页面录入计划会话和可选的延迟会话。事件引擎采用开盘价和零滑点、10% 成交量参与率及库按范围解析的市场费用。合成佣金假设为万分之三、每笔最低 5 元。界面显式标注模拟语义。来源策略须未绑定组合快照，支持保持、整数买卖和整数目标股数信号。

黄金样本使用已验收的真实固定 Dataset 生成 100 股目标信号，另用两场合成行情验收撮合假设。计划会话为 2026-11-26，延迟一场后在 2026-11-27 以 10.50 元模拟买入 100 股。佣金 5 元，税费 0 元，期末现金 8,945 元、持仓 100 股、权益 10,045 元。独立 Python 按公开契约读回冻结请求后执行，原生结果正文、请求摘要、结果摘要和制品内容摘要均与平台 Worker 一致。后续可通过公开 `BacktestRunRequest.from_dict` 和 `EventBacktester.run` 重放。[冻结输入](evidence/os-p04-s04/frozen-input.json) [公开请求](evidence/os-p04-s04/public-request.json) [原生回测制品](evidence/os-p04-s04/native/backtest/reference.json) [宿主投影](evidence/os-p04-s04/worker-projection.json)

Chrome 验证了入口、键盘选择日期、提交中禁用、过早会话的 422 和纠正、Worker 状态更新、原始读回故障恢复、来源回链，保持信号的空成交和空仓，以及 1440 × 900 和 390 × 844 布局。同键同输入复用，同键不同输入返回 409，其他账号发起及读取均返回 404。[Chrome 记录](evidence/os-p04-s04/chrome.json) [桌面回测结果](evidence/os-p04-s04/desktop-backtest-result.png) [窄屏回测结果](evidence/os-p04-s04/mobile-backtest-result.png)

API 定向回归 143 项、Vitest 275 项和 Web 构建通过，开发源码装配、OpenAPI、静态检查与策略权威门禁通过。独立 PostgreSQL 从空库升级至 0140 并完成 Worker 闭环。附加 PostgreSQL 回归 50 项通过，既有 `test_program_run_migration_round_trip` 在测试准备时直接删除 `program_runs`，被因子比较视图的外键阻止。[机器证据](wealth-os-fixed-backtest-evidence.json)

## 后续轮次输入

| 边界 | 当前状态及去向 |
| --- | --- |
| 回测基准和区间图表 | S05 使用同一原生制品中的 `equity_curve`、`performance` 和单位。黄金请求未绑定基准。独立基准需要 WealthQuant 公共基准结果及可比口径，缺失时只影响基准展示。 |
| 逐条账本、成本与规则解释 | S06 使用已保存的原生 `ledger`、`fills`、`event_trace` 和规则证据。宿主负责分页与回链。 |
| 权重、分数股与非空起始持仓 | 当前数量情景拒绝这些输入。S07 如需权重比较，使用公开目标组合 mapper 和显式权益、价格与取整政策。分数股和非空起始持仓的事件语义由 WealthQuant 公共契约提供。 |
| 真实固定行情与市场覆盖 | S08 需另选可覆盖信号后成交日的授权行情、交易会话及规则证据，并通过 WealthQuant 公共行情接口接入。合成会话只验收本轮规格。 |
| 发布 | 当前验收使用相邻 editable 源码及开发锁。非开发准入须另验不可变 wheel 和发布清单。 |
