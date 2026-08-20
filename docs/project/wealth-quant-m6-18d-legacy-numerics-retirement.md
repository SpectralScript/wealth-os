# WealthQuant M6.18D 隔离旧数值算法退役

状态：已完成
完成日期：2026-08-19
适用范围：development-only 绿地代码清理，不涉及数据库、对象存储或外部环境

## 结论

M6.17 仅允许作为迁移证据隔离保存的旧数值源码已经物理删除。WealthOS 不再保存协方差估计、
因子风险估计、历史尾部风险、前瞻情景模拟、最小方差优化或示例策略引擎的第二套实现；对应能力由
独立 WealthQuant 包拥有，WealthOS 只能通过 `QuantGateway` 与 Quant Worker 使用。

本批次删除：

- `app/risk/covariance.py`、`factor_model.py`、`forward_scenarios.py`、
  `historical_simulation.py`、`optimizer.py`；
- `app/strategies/` 下的旧 momentum、mean-reversion 与策略协议源码；
- 4 个只验证上述隔离实现的旧数值测试；
- WealthOS 对 PyPortfolioOpt 和由它独占引入的 scikit-learn 的直接依赖。

## 保留边界

以下内容不是量化数值内核，继续属于 WealthOS：

- `risk/base.py`、`risk/engine.py`：订单现金、持仓、T+1、整手和数据时效等业务风控规则；
- `risk/budget.py`：用户风险预算、市场冲击映射和政策约束解释；
- `services/xirr.py`、绩效归因和账本汇总：真实组合的业务解释与展示；
- 风险事项、审批、豁免、真实组合、订单、审计及 UI/API 契约。

任何需要统计估计、矩阵运算、模拟、优化、因子模型或回测的功能，必须先成为 WealthQuant 的稳定
Python 公共能力，再由 WealthOS 的 Gateway/Worker 接入；不得在平台侧增加“临时”实现或失败回退。

## 禁止复生门禁

`scripts/verify_wealth_os_m6_18d_legacy_numerics_retirement.py` 持续验证：

1. 9 个旧源码文件和 4 个专属测试物理不存在；
2. application 与 tests 不得重新导入已退役模块；
3. WealthOS 不得重新声明 PyPortfolioOpt 直接依赖；
4. QuantGateway 必须继续暴露风险、协方差、尾部风险、前瞻风险、优化、因子风险和回测端口；
5. 本记录与 CI policy 门禁必须同时存在。

本批次未执行数据库删表、对象删除、远端 push、tag、发布或 staging/production 操作。
