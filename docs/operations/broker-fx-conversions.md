# IBKR 真实换汇（已停止支持）

类型：历史兼容说明
状态：停止支持
最后核验：2026-07-21
权威范围：IBKR broker 换汇路径的退役边界

IBKR broker 换汇已退出支持范围。相关 endpoint、Worker 状态机、环境变量和 connector
代码即使仍存在，也不得在 development、staging 或 production 调用、配置或验收，
不得据此声明具备真实换汇能力。

当前仅支持 simulated 账户的显式换汇与账本结算。QMT（miniQMT）或 PTrade 如需真实
换汇，必须在各自独立 connector 中按正式 SDK 字段、账户能力和最小权限重新设计，
并单独完成影子运行、对账与 L2 准入；不得复用遗留 IBKR 协议作为兼容路径。

真实交易支持边界见
[QMT（miniQMT）与 PTrade 真实交易接入边界](qmt-ptrade-connectors.md)。
