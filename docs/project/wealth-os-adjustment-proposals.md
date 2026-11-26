# OS-P07-S09 固定组合调整建议

## 使用与证据

在 `/risk/exposures` 打开当前账本的固定风险，点「比较调整候选」，或在 `/decisions/proposals` 选择本人真实账户与风险记录。风险须已完成且满足阈值，或有仍有效的人工例外。选定的风险结果摘要也参与登记校验。重复提交等价的固定输入返回原建议和运行。

两套方案使用同一 S06 估值及 S08 风险运行的固定权重和日协方差。两者均以降低方差为目标，沿用风险记录的单证券上限，并由用户设定现金上限及两档单向换手上限。技术结果给出目标权重、年化波动率、换手、约束检查以及优化请求与结果摘要。若权重上限之和不足，展示不可行原因。参考确定性求解器找不到可行起点时，展示求解限制与失败证据。平台以 S08 年化波动率阈值核对各候选，即使来源风险存在例外，候选超限仍需显示。

线性估算以用户输入的基点费率和非现金资产双边名义额为依据，金额采用冻结组合的 CNY 净值。成本用于比较方案。建议保存估值、检查点、风险运行、适用例外、候选请求和技术结果的引用。账本冲销或冻结例外到期后，继续提供原结果与失效原因。

## 实现边界

| 事实 | 责任与路径 |
| --- | --- |
| 最小方差、技术风险及成本估算 | WealthQuant 的 `OptimizationRequest`、`DeterministicMinimumVarianceOptimizer` 和 `wealth_quant.portfolio.adjustment.estimate_linear_rebalance_cost`。 |
| 本人账户授权、限期例外、业务阈值、建议履历与审计 | WealthOS 的 `AdjustmentProposal` 与 `/api/v1/adjustment-proposals`。0154 迁移只保存账户、风险、估值、运行和输入摘要的关系。 |
| 有界技术结果 | 唯一 `QuantGateway` 经现有平台 ProgramRun、发件箱、Celery Worker 和隔离子进程调用。技术投影保存在该运行内。 |
| 研究与策略证据 | P04-S08 的固定技术结果通过原研究引用回读。当前候选使用同一估值的风险矩阵，S10 可分别引用策略结果与本轮候选。 |
| 实际持仓与资金 | 继续由期初、外部事实确认和冲销流程管理。生成建议只写建议引用、平台运行和审计。 |

开发采用相邻 WealthQuant editable 源码与已冻结的开发锁。本轮验收使用真实账户数据结构的合成离线账单，支持正净值、现金及 1–12 只证券的单一 CNY 组合。候选仅覆盖当前资产集合。市场冲击、流动性容量、跨币种、实际执行成本、全局最优性与生产 wheel 发布待独立验收。精确优化与额外技术证据由 WealthQuant 公共契约负责。

## 复验

在仓库根目录执行 `./scripts/wealth-os-ci development`，检查源码装配、开发锁和公共运行样本。API 下运行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_adjustment_proposals.py tests/test_portfolio_risk.py tests/test_program_run_execution.py tests/test_program_run_console.py tests/test_migrations.py`。预期固定风险未就绪或豁免过期时阻止登记，等价输入复用运行，主方案与严格低换手失败可回读，账户冲销只改变适用状态，建议登记未新增资金流水或订单。定向失败时，先核对来源身份、固定风险状态和 ProgramRun 回执。

合成离线账单验收中，主方案年化波动率从 2.7996% 降至 0.8709%，单向换手 11.0316%，按 10 bps 费率估算成本 15.43 元。低换手方案的 1% 上限下，确定性参考求解器未找到可行起点。另用现金上限过低的输入验证了数学上不可行的分支。直接调用 WealthQuant 与实际 Worker 的优化及成本摘要一致。PostgreSQL 保留一条成功建议审计，候选子进程退出并回收，冲销后仍可读同一结果。

Chrome 以 1440 × 900 和 390 × 844 验证风险回链、候选登记、Worker 状态、目标权重、成本、失败证据、一次临时 503 后键盘重试及跨账号隔离。[浏览器记录](evidence/os-p07-s09/browser-report.json) · [桌面截图](evidence/os-p07-s09/desktop-proposal.png) · [移动截图](evidence/os-p07-s09/mobile-proposal.png) · [运行证据](evidence/os-p07-s09/runtime-evidence.json) · [验收清单](wealth-os-adjustment-proposals-evidence.json)

## S10 输入

使用建议 ID 与方案键、建议输入及结果摘要、估值 ID 和摘要、风险 ID 和结果摘要、例外 ID 与到期时间、所属账户和账本检查点。提交正式人工决定时重新核对当前权限、来源和候选阈值。研究项目/结论版本及 P04 固定策略结果可作为独立证据引用。下一轮负责冻结这些引用、记录人工理由、确认、撤回及取代。
