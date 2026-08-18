# WealthQuant 能力级 shadow 与切换手册

状态：M6.15 development 迁移已关闭；首次非开发部署前必须重新执行 M6.1
适用范围：WealthOS 调用 WealthQuant 的单项量化能力

## 不可违反的顺序

本手册的 `legacy → shadow → wealth_quant` 顺序仅用于未来首次 staging/production 切换。当前项目从未部署
staging/production；development 已通过绿地决定完成权威切换，M6.13 又关闭了剩余量化技术 ORM writer，
M6.15 已完成关闭审计。不得把下文 legacy 回滚说明用于恢复已删除的 WealthOS 技术入口，也不得
dual-write。

## 1. 建立基线

确认旧路径测试、WealthQuant compatibility、所需 optional dependency、输入单位和业务窗口清单均已
冻结。保存当前镜像、配置版本、数据库备份/对象清单和回滚负责人。生产环境还必须持有 M6.1
`COMPLETE` 报告；`BLOCKED_NO_TARGET` 不能用人工说明替代。

## 2. 开启 shadow

组合优化仅修改 API 服务环境变量：

```text
WEALTH_QUANT_PORTFOLIO_OPTIMIZATION_MODE=shadow
WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS=BLOCKED_NO_TARGET
WEALTH_QUANT_CUTOVER_AUTHORIZED=false
```

发布后抽查新 `portfolio_optimization_runs.diagnostics.quant_shadow`。权威结果必须仍为
`selected_backend=legacy`；候选失败应为 `candidate_failed`，用户结果和旧实现一致。证据中只能出现 hash、
差异路径和数值差，不能出现原始权重、协方差、secret 或 vendor exception。

## 3. 形成 assessment

按获批业务窗口导出不可变 `quant_shadow` 摘要，在受控 Python 作业中还原
`QuantShadowEvidence`，调用 `assess_quant_cutover(policy, evidence, compatibility)`。组合优化最低门槛：

- 可比较样本至少 20；
- 最近连续匹配至少 5；
- mismatch 与 candidate failure 比例为 0；
- `portfolio.cvxpy` 存在且 `cvxpy=true`；
- M6.1 production inventory 已为 `COMPLETE`。

将 assessment 内容、样本查询范围、排除理由和 `evidence_report_hash` 作为同一变更单附件。任何人工
修改或重新选择样本都会改变报告 hash，必须重新审批。

## 4. 维护窗口切换

只有审批完成后，才在同一次受控配置变更中设置：

```text
WEALTH_QUANT_PORTFOLIO_OPTIMIZATION_MODE=wealth_quant
WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS=COMPLETE
WEALTH_QUANT_CUTOVER_AUTHORIZED=true
WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE=<change-or-approval-id>
WEALTH_QUANT_CUTOVER_EVIDENCE_HASH=sha256:<approved-assessment-hash>
```

先执行配置校验和 compatibility probe，再滚动一个实例。检查新运行的
`selected_backend=wealth_quant`、model/solver 版本、风险预算、约束证据和 API 响应；旧实现只作为反向
shadow，不得写第二份业务事实。

## 5. 观察与回滚

出现 candidate failure、连续 mismatch、版本漂移、CVXPY 不可用、延迟/资源越界或业务约束异常时：

1. 停止继续扩大流量；
2. 保存当前 evidence hash、运行 ID、镜像和配置；
3. 通过审批配置把该单项能力显式改回 `legacy`；
4. 验证新请求 `selected_backend=legacy`；
5. 不合并新旧写入，不改写历史运行，不用 silent fallback 掩盖故障。

回滚不删除 WealthQuant 证据，也不自动授权下一能力。每项能力重新从自己的基线和 shadow 样本开始。
