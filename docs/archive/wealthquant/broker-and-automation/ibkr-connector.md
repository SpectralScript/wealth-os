# IBKR Connector（已停止支持）

类型：历史兼容说明
状态：停止支持
最后核验：2026-07-21
权威范围：IBKR connector 的退役边界

IBKR 已退出 WealthQuant 真实交易供应商支持范围。不得在 development、staging 或
production 部署 IBKR connector，不得为其配置 profile、endpoint、账户白名单或凭证，
也不得把任何 IBKR 连接纳入影子运行、L2 准入或发布验收。

仓库中可能仍存在 IBKR connector 兼容代码和历史配置，它们属于待清理的遗留实现，
不构成可用能力或兼容承诺。确需迁移启用系统前的历史事实时，只能使用受审、离线、
不可下单的通用账单导入链路；该例外不包括实时账户同步、订单提交或成交回报。

真实交易唯一支持白名单、接入门禁和后续实现要求见
[QMT（miniQMT）与 PTrade 真实交易接入边界](qmt-ptrade-connectors.md)。
