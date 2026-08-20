# M6.17：单一量化权威

状态：`COMPLETE`
日期：2026-08-18
适用工程：WealthOS；WealthQuant 公共 API 为被消费契约

## 结论

WealthQuant 是 WealthAtlas 唯一的量化技术事实与计算权威。WealthOS 不再选择、影子双跑或回退到平台内量化实现，只承担身份权限、HTTP 契约、任务编排、业务事实、审批和数字化平台能力。

允许的运行时调用链只有两条：

```text
WealthOS API -> application QuantGateway protocol
             -> infrastructure WealthQuantGateway
             -> wealth_quant public API

WealthOS Quant Worker -> application use case
                      -> shared QuantGateway dependency
                      -> wealth_quant public API
```

## 权威边界

| 领域 | 唯一 owner | WealthOS 职责 | 禁止项 |
| --- | --- | --- | --- |
| L1—L4、PIT、Snapshot、manifest | WealthQuant | 凭证授权、平台目录与 API 投影 | 自建量化数据事实、旁路读写技术 ORM |
| 研究、Qlib、训练、模型注册与制品 | WealthQuant | 用户权限、任务编排、人工采用与业务引用 | 平台 Python 沙箱、第二套研究运行时、自动采用 |
| 回测、风险估计、因子风险、组合优化 | WealthQuant | 输入授权、结果展示、业务审批和决策事实 | legacy/shadow 双跑、静默回退、平台数值实现装配 |
| 组合账本、调仓、订单、券商与业务风控 | WealthOS | 唯一业务 owner | 下沉到 WealthQuant 或让 WealthQuant执行外部写入 |

`app/risk/base.py`、`app/risk/engine.py` 与 `app/risk/budget.py` 是 WealthOS 的业务风险规则和决策门禁，不产生量化模型、协方差、因子暴露或优化技术事实，因此不构成第二量化权威。

## 本阶段收口

- 删除 `quant_shadow.py`、`quant_portfolio_optimization.py` 与专属 shadow/cutover 测试；
- 删除组合优化的 `legacy/shadow/wealth_quant` 后端选择配置；任何环境都不存在可配置回退；
- `QuantCapability` 归入 `quant_authority.py`，权威报告升级为 `wealth-os.quant-authority/v2`，所有能力的 `selected_backend` 恒为 `wealth_quant`；
- QuantGateway 不再暴露 `plan_legacy_import` 与 `compatibility.legacy_readonly`；迁移历史只留在文档/审计工具，不进入业务运行时；
- WealthQuant Python 包只能由 `infrastructure/wealth_quant/gateway.py` 直接导入，Gateway 只能由统一依赖工厂构造；
- 非开发环境继续保留生产只读盘点、显式授权和证据哈希准入。它们只决定是否允许启动，不选择量化后端；
- 缺少 WealthQuant 公共能力、版本不兼容或可选依赖不可用时失败关闭，返回明确阻断，不执行平台算法。

## 隔离的迁移证据

`app/risk/optimizer.py`、`covariance.py`、`factor_model.py`、`forward_scenarios.py`、`historical_simulation.py` 与 `app/strategies/` 是 quarantined legacy numerical source，仅用于历史迁移证据核对：生产代码不得导入、API/Worker 不得装配、不得新增调用者。物理删除需要单独的精确清理批次，避免与 WealthOS 业务风险规则混删。

这项隔离是单向的：允许继续减少文件，不允许恢复运行时消费者。M6.17 机器门禁扫描生产导入图并在出现任何消费者时失败。

## 配置与失败语义

- development：直接以 WealthQuant 为唯一权威；不再需要 development authority 开关或能力清单；
- staging/production：必须有 `WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS=COMPLETE`、显式授权、审批引用和有效证据哈希；
- 所有环境：没有 legacy/shadow 配置；准入失败、版本不兼容、能力缺失或依赖缺失均失败关闭；
- Qlib 仍要求显式 `WEALTH_QUANT_QLIB_PROVIDER_URI`，因为 provider 数据不是可隐式推断的默认值。

## 验收

`scripts/verify_wealth_os_m6_17_single_quant_authority.py` 固定以下不变量：

1. 旧 shadow/组合优化旁路文件不存在；
2. 只有唯一 infrastructure adapter 直接导入 `wealth_quant`；
3. 只有统一依赖工厂构造 `WealthQuantGateway`；
4. 生产代码不导入隔离旧算法；
5. 配置不能选择 legacy/shadow，权威报告恒选 WealthQuant；
6. 旧量化 API、旧迁移 Gateway 能力不能恢复；
7. 本文档与 `policy` 门禁同时存在。

M6.17 完成后，“量化能力不可用”只表示 WealthQuant 契约或运行时未满足，绝不表示 WealthOS 可以接管计算。
