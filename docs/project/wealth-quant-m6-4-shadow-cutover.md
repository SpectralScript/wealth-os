# M6.4：逐能力 shadow 与切换

状态：能力级框架与组合优化先导已落地；development 绿地门禁已解除
最后核验：2026-08-18

## 结论

M6.4 不做全局开关，也不把“安装了 WealthQuant”解释成“可以切生产”。WealthOS 现在按单项
`QuantCapability` 选择 `legacy / shadow / wealth_quant`：

- `legacy` 只执行旧实现；
- `shadow` 先执行旧实现并把它作为唯一返回值，再尽力执行 WealthQuant；候选失败不会影响用户结果；
- `wealth_quant` 只把 WealthQuant 结果作为权威结果，旧实现仅做反向 shadow；候选失败时 fail closed，
  不允许静默回退。

首条真实接入能力是 `portfolio.optimization`。默认仍为 `legacy`；当前没有 production/staging，因而
不存在生产切换。development 可在绑定 `WQM-DEC-GREENFIELD-001` 后显式使用 WealthQuant 权威模式。

## 能力矩阵

| 能力 | M6.4 路由状态 | 默认模式 | 切换前专用证据 |
| --- | --- | --- | --- |
| `portfolio.optimization` | 已接入真实 API/service；PyPortfolioOpt ↔ WealthQuant CVXPY 双跑 | `legacy` | 至少 20 个代表窗口、最近连续 5 次匹配、0 mismatch、CVXPY 可用 |
| `risk.projection` | 通用执行器已支持，业务 use case 未接线 | `legacy` | 波动、VaR/ES、贡献之和及极端权重窗口 |
| `risk.factor` | Gateway 已有能力，业务 use case 未接线 | `legacy` | exposure、协方差、特异风险、R² 和缺失窗口 |
| `backtest.vectorbt_screen` | Gateway 已有能力，业务 use case 未接线 | `legacy` | 费用、空信号、跨标的、版本与稳定指标窗口 |
| `backtest.event` | Gateway 已有能力，业务 use case 未接线 | `legacy` | fill、blocked reason、ledger、公司行动和结果 hash |
| `compatibility.legacy_readonly` | Gateway 已有只读规划，未授权生产制品切换 | `legacy` | M6.1 实存 identity、冲突与对象回读 |
| `data.snapshot_read` | 尚未接线 | `legacy` | PIT、manifest、receipt、代表查询与对象回读 |
| `research.qlib_workflow` | 尚未接线；必须走 Worker | `legacy` | 固定 DatasetSnapshot、运行隔离、制品 identity 与失败恢复 |

“Gateway 已有能力”不等于“平台 use case 已切换”。未列为已接入的能力不得配置 shadow 或
WealthQuant 权威模式。

## 组合优化语义桥接

旧 WealthOS 优化器消费年化协方差并使用 `__CASH__`；WealthQuant 风险契约消费日频协方差并使用
`__cash__`。adapter 在边界显式完成：

- 协方差除以 252；
- L2 正则系数同步除以 252，保持目标函数相对尺度；
- 现金资产与所有线性约束系数双向映射；
- WealthQuant 年化波动率、权重、换手率和约束证据再映射为现有平台结果。

shadow 比较只使用稳定数值投影，不比较 solver 文本或 model label。当前绝对容差 `5e-6`、相对容差
`5e-5`，最多记录 50 个差异路径。

## 证据与安全边界

每次成功创建组合优化运行，`PortfolioOptimizationRun.diagnostics.quant_shadow` 保存不可变证据摘要：

- capability、mode、实际选中 backend、outcome、时间与 policy 版本；
- 输入、旧输出、候选输出和整份证据的 SHA-256；
- 差异路径、差异类型、绝对/相对差，不保存输入值或输出值；
- WealthQuant package/public API 版本和脱敏错误码。

vendor 异常文本、来源 secret、原始组合载荷不会进入 shadow 证据。业务输入仍按原有组合优化审计规则
保存，不因 shadow 复制一份。`assess_quant_cutover` 只接受同能力的可比较证据，按 evidence hash 去重，
检查样本数、连续匹配、mismatch rate、生产盘点、公共能力与 optional dependency，并把阈值、兼容
版本和依赖状态纳入内容寻址报告 hash。审批在 assessment 之后单独完成。

## 权威切换门禁

`wealth_quant` 模式必须同时满足：

1. M6.1 production inventory 为 `COMPLETE`，或当前确为 development-only 且绑定
   `NOT_APPLICABLE_GREENFIELD` 决策；
2. 显式 `cutover_authorized=true`；
3. 非空变更/审批引用；
4. 已批准 assessment 的 `sha256:` 报告 hash；
5. 当前 wheel 的 public API 与能力兼容；
6. 本能力所需 optional dependency 已安装。

Settings 在应用启动时先校验 1—4；执行器在每次调用前再校验全部条件。任一条件缺失均阻断，已切换
能力执行失败也不会静默调用旧实现。回滚必须通过受审配置把该能力显式改回 `legacy`，不能在代码中
临时 fallback。

## 代码位置

- `app/application/quant_shadow.py`：通用路由、比较、证据与 assessment；
- `app/application/quant_portfolio_optimization.py`：组合优化语义 adapter；
- `app/api/v1/portfolio_optimizations.py`：按部署配置构造能力策略；
- `app/services/portfolio_optimizations.py`：保存选中结果与 shadow 证据；
- `tests/test_wealth_quant_shadow_cutover.py`：路由、脱敏、门禁、单位/现金映射和真实双跑测试。

## 当前状态

M6.1 已按用户确认记录为 `NOT_APPLICABLE_GREENFIELD`。该状态只解除不存在的生产 inventory/soak，
不自动把未接线 use case 描述为已迁移，也不授权删除 development 数据。风险、回测、数据与 Qlib 的
平台接线继续按能力演进；它们对应的 API、ORM、Worker、审计和平台 adapter 已在 M6.5 明确 `KEEP`，
不再作为宽泛目录删除候选。首次 staging/production 前必须恢复真实 M6.1 门禁。
