# 市场规则

类型：领域规则参考
状态：稳定
最后核验：2026-07-18
权威范围：市场规则类别、历史生效语义和消费约束

市场规则是一等数据，不能硬编码在策略、回测、风控或订单逻辑里。

## 核心原则

每组规则至少包含：

```text
market
exchange
effective_from
effective_to
rules
source
created_at
```

回测、信号、风控和订单都必须按模拟或实际交易日期选择当时有效的规则版本。

## 规则类别

- 交易日历。
- 交易时段。
- 结算周期。
- 每手股数。
- 最小报价单位。
- 涨跌幅限制。
- 停复牌。
- 卖空约束。
- 手续费和税费。
- 沪深港通资格。

## 首批市场

首批支持市场：

- 中国 A 股。
- 香港股票。

后续扩展：

- 美股。
- 全球 ETF。
- 基金。
- 债券。
- 期权研究。
- 多币种资产。

## 设计要求

- 规则必须支持历史版本和生效日期。
- 当前规则和历史规则不能互相覆盖。
- 回测必须使用历史交易日对应规则，而不是当前最新规则。
- 策略代码只消费规则查询结果，不直接判断市场制度。

## 交易成本规则

系统把券商佣金、监管费用组件和滑点假设保存在 `InvestmentPolicy` 版本中，用于个人中低频再平衡、订单购买力预占、模拟成交和回测。`transaction-cost-v2` 支持按成交额、按股、最低/最高费用和逐组件取整；规则及来源随政策冻结，而不是在执行时读取“当前费率”回算历史订单。2026-07-19 核验的默认值为：

| 市场 | 可编辑券商佣金 | 默认监管费用组件 | 保守滑点 |
|---|---:|---|---:|
| CN | 2.5bp，最低 5 元 | 双向过户费 0.1bp；卖出印花税 5bp | 5bp |
| HK | 3bp | 双向印花税 10bp、SFC 0.27bp、AFRC 0.015bp、交易费 0.565bp、交收费 0.42bp | 8bp |
| US | 0；可配置每股佣金和单笔上下限 | 卖出 Section 31 0.206bp；FINRA TAF 每股 0.000195 美元、单笔最高 9.79 美元 | 5bp |

来源与口径：

- CN 印花税按卖方 0.5‰，交易经手费等通常包含在券商佣金估算内；0.1bp 用作过户等非佣金成本的启动估算。参考[上海证券交易所股票投资费用说明](https://one.sse.com.cn/onething/gptz/)与[上交所收费一览表](https://www.sse.com.cn/services/tradingservice/charge/ssecharge/)。
- HK 股票印花税按成交额 0.1% 且每一方逐笔向上取整至 1 港元；SFC、AFRC 和交易费逐项取整至分。股份交收费按交易所参与者的保守转嫁口径估算，实际是否由券商转嫁仍以账户收费表为准。参考[HKEX 证券交易收费](https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/Securities-%28Hong-Kong%29/Trading/Transaction?sc_lang=en)与[HKEX 结算收费](https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/Securities-%28Hong-Kong%29/Clearing-and-Settlement/Operational?sc_lang=en)。
- US Section 31 自 2026-04-04 起为每百万美元 20.60 美元；2026 年 FINRA TAF 为每股 0.000195 美元、每笔最高 9.79 美元，均仅作用于卖出。参考[SEC 2026 Section 31 费率公告](https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2)与[FINRA 2026 Trading Activity Fee](https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule)。

券商佣金、每股佣金、最低/最高佣金和滑点可由用户按账户合同修改；监管组件由“恢复市场默认估算”载入。市场规则或监管费率变化时必须创建新政策版本，不得覆盖历史建议证据。旧政策及旧订单继续由 `transaction-cost-v1` 解释，系统不会静默升级。

## 再平衡消费语义

再平衡建议按目标日和证券交易所选择全部生效中的 `MarketRule`，把规则 ID、生效区间和内容冻结到逐腿 `execution_constraints`。估值优先使用目标日及以前最新的正式日线；只有正式行情缺失时才使用持仓缓存价，并强制人工复核。

- 交易日历缺失或目标日休市：建议仍可作为下一开市日计划，但进入 `review`。
- `price_limit_pct` 存在且参考日价格位于交易方向边界：进入 `review`，提示下一日成交不确定。
- `trading_enabled=false`：直接阻断该腿。
- TuShare `suspend_d` 已进入 `InstrumentTradingStatus`：成功完整日覆盖为有效股票/ETF 生成 `trading`、`suspended`、`resumed` 事实，日内停牌保存状态边界，上游修订追加 point-in-time 版本。不得用成交量为零推断停牌。
- production 的 paper/实盘订单只接受与提交当地交易日相同的状态事实；缺失或前一交易日证据分别以 `instrument_trading_status_missing` / `instrument_trading_status_stale` 阻断。
