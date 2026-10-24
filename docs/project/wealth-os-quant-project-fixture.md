# WealthOS 量化项目代表性样本

类型：产品证据与测试 fixture
状态：当前参考 fixture
最后核验：2026-08-11
计划引用更新：2026-09-12
权威范围：数据快照、策略版本、回测生命周期、恢复、可复现性和结果比较的合成验收输入

## 交付结论

[样本目录](../../apps/api/tests/fixtures/wealth_os/quant_project/README.md)提供一套完全合成、
无个人信息、无真实行情、`CC0-1.0` 的低频量化项目图谱：

- 一个量化项目和两个候选策略版本；`v2` 仅把 `lookback_sessions` 从 20 改为 60，保留
  `supersedes`、代码 hash、来源 commit、运行时、参数和人工采用边界。
- 一个数据快照 bundle 固定日线、公司行动与基准三类依赖，以及 Release 读取、PIT、历史成分、
  原始价格、质量、时区、`as_of/known_at`、schema、行数和逐资产 hash。
- 一个执行环境固定 Python、引擎语义、依赖锁、容器镜像、日历、时区、随机种子和禁网策略；
  每个 run 的规范化输入都引用同一快照与环境 hash。
- 五个 run 精确覆盖三个成功、一个不可重试输入失败和一个用户取消，共六个 attempt；失败保存分类、
  可重试性、中文说明、诊断制品和恢复动作，取消保存请求时间、原因和“没有已提交结果”证据。
- 恢复 run 的 attempt 1 因 Worker 心跳丢失失败，attempt 2 复用完全相同的冻结输入成功；其
  input fingerprint 和 result hash 均与基线一致，证明可复现恢复。
- 三份成功结果使用统一收益、基准、超额收益、波动、Sharpe、最大回撤、换手、费用、交易数和
  期末权益口径。比较先检查快照、环境、区间、universe、基准、费用、滑点、日历和 seed；失败或
  取消结果明确禁止比较。
- challenger 虽然收益较高，但波动、回撤、换手和费用也更高。样本不能只按收益自动排名，禁止
  自动采用策略、自动写入投资决定或自动创建订单，全部结果仍需人工解释和批准。

`fixture-manifest.json` 固定精确文件集合、SHA-256、许可、脱敏和目标契约；
`expected-contract.json` 固定运行/attempt/结果/比较计数、恢复关系、不可比较集合和决策边界。

## 当前实现边界

仓库当前已有 `StrategyVersion`、`ResearchRun`、`BacktestRun`、`JobRun` 和运行制品等相邻能力，
但还没有正式的 `QuantProject`、`FactorVersion`、`Experiment`、统一 `ModelEvaluation` 或完整的
多运行可比性模型；失败和取消运行也尚未统一映射为目标量化对象。因此本制品只冻结
`REFERENCE_OS_P02` 参考 fixture（既有固定标记，不映射当前开发阶段）和验收语义，不新增生产 API、数据库迁移、Worker、策略执行、
自动晋级或前端页面。

正式对象所有权、运行 fingerprint、历史兼容映射、偏差门禁、实验配置、长运行、
取消/恢复、结果展示、比较、人工采用和退役统一按[开发计划](wealth-os-development-plan.md)的因子、策略、模型与周期运行轮次实施。
本样本不连接真实市场、外部账户或券商，也不能被解释为策略有效性证明。

## 验证

```bash
python3 scripts/verify_wealth_os_quant_project_fixture.py
uv run --project apps/api pytest -q --noconftest \
  apps/api/tests/test_quant_project_fixture.py
```

校验器验证稳定文件 hash、规范化快照/环境/输入/结果 hash、脱敏、策略版本差异、attempt 时间线、
失败分类、取消证据、恢复关系、结果指标、可比性 allowlist、精确指标差值和人工决策边界。十二项
定向测试覆盖只读重复验证、hash 漂移、刷新 hash 后的语义篡改、快照与环境冻结、策略版本、四类
生命周期、终态无结果、确定性恢复、可比/不可比路径和禁止自动采用。
