# 券商账单与公司行动实际结果导入

类型：数据契约参考
状态：维护中
最后核验：2026-07-21
权威范围：迁移前历史账单及公司行动实际结果的离线文件契约、校验、审查与落账边界

完整历史账单用于补建 WealthQuant 启用前的日终账本和成交证据，使历史绩效可以从不可变快照安全重建。独立 `corporate_action` 文件可补录当前券商已发生的股息、预扣税、现金替代和拆并股结果。两种模式都不会用历史记录覆盖今天的现金或持仓。

本能力是离线事实迁移，不是实时券商接入。IBKR Flex 与富途 OpenD adapter 仅为遗留
历史文件保留，不能读取实时账户、提交订单或作为真实交易准入证据；真实交易供应商
白名单仅包含 QMT（miniQMT）和 PTrade。

## 使用流程

1. 在“设置 → 交易接入”打开“导入券商账单”；通用迁移先下载标准模板。
2. 从券商原始日结单整理 CSV；优先上传文件，也可粘贴 CSV 内容。
3. 选择与账单币种一致的现有账本账户并提交预检。
4. 核对期间、快照数、成交数、资金流、公司行动数、逐行标准化结果和 findings。
5. 只有 `review` 批次可由 `admin` 或 `trader` 填写至少 10 个字的理由后应用；也可显式驳回。
6. 应用后再运行相应日期的绩效重建。导入生成的历史持仓没有可证明的策略来源时，归因保持 `unassigned_import`。

`blocked` 批次不可就地修改。修复源数据后应重新导入新文件，保留旧批次作为失败证据。

## 文件约束

- `source_format` 固定为 `wealthquant-broker-history-csv-v1`。
- UTF-8 CSV，表头不得重复；请求正文最多 2,000,000 个字符。
- 单批最多 5,000 条非空记录。
- `record_type`、`record_date`、`currency` 是通用必填列。
- `record_date` 使用 `YYYY-MM-DD`；成交的 `traded_at` 必填，资金流水可选，提供时都必须包含时区且本地日期与 `record_date` 一致。
- 同一用户、账户和标准化文件 SHA-256 只形成一个批次；调用方还必须提供 8–120 字符的幂等键。
- 文件名只保留末级名称；每一原始行、标准化行、finding 和行哈希都会持久化。

上述约束属于通用 CSV 端点。遗留 IBKR 原始报表必须走专用离线
`/ibkr-flex-corporate-actions` 端点，客户端不能在通用端点自行声明
`ibkr-flex-corporate-actions-v1`。专用 adapter 接收 XML 或 IBKR 分段 CSV，
以 `ActionID` 关联 Corporate Actions、Dividends 和 Withholding Tax，转换后再复用
本契约的 `corporate_action` 审查和落账。配置、字段和金额口径见
[IBKR Flex 公司行动导入](../operations/ibkr-flex-corporate-actions.md)。

遗留富途 OpenD 原始资金流水必须先离线导出，再走
`/futu-opend-cash-flow/preview`，再由操作人逐条把稳定 `cashflow_id` 标记为
税前股息、预扣税或忽略，并通过 `/futu-opend-cash-dividends` 绑定唯一
`awaiting_broker` 纯现金 entitlement。adapter 只核对方向、金额、币种和交收日，
不解析 `cashflow_type` 或 `cashflow_remark` 猜证券/税务语义；只有净额而无法证明
税前金额与税额时拒绝导入。导出、账户上下文和恢复规则见
[富途 OpenD 现金股息导入](../operations/futu-opend-cash-dividends.md)。

## 记录类型

| `record_type` | 必填业务字段 | 语义 |
| --- | --- | --- |
| `balance` | `cash_balance`、`available_cash` | 指定日期的日终现金；两者非负且可用现金不大于现金余额 |
| `position` | `market`、`symbol`、`quantity`、`available_quantity`、`average_cost`、`last_price`、`market_value` | 指定日期的完整非零日终持仓；市值必须等于数量乘收盘价 |
| `trade` | `external_id`、`traded_at`、`market`、`symbol`、`side`、`quantity`、`price` | 券商实际成交；佣金、税费和其他费用可为零但不可为负 |
| `cash_flow` | `external_id`、`cash_flow_type`、`amount`；可选 `traded_at` | 外部本金流；首版只接受正数 `deposit` 和负数 `withdrawal`。提供真实时间后可进入精确 XIRR，否则按账本日中点估计并降级 |
| `corporate_action` | `external_id`、`market`、`symbol`、`corporate_action_type`、`gross_cash_amount`、`tax`、`cash_in_lieu`、`share_quantity_delta`；多候选时填写 `entitlement_id` | 券商实际公司行动结算；现金字段非负，预扣税不高于税前现金，股份变化可为正或负 |

股息、利息、公司行动和内部换汇不得伪装成 `deposit`。这些收益若被错误标记为外部本金，会污染 TWR 和资金加权收益。`corporate_action` 的 `external_id` 对应券商唯一 transaction ID；同一账户、券商和 ID 只能结算一次。

## 日终守恒

每个 `record_date` 必须且只能有一条 `balance`，该日期出现的全部 `position` 行共同构成完整持仓；零持仓不写行。

从第二个快照日起，系统逐日验证：

```text
当日现金
  = 前一快照现金
  + 当日成交净现金影响
  + 当日 deposit / withdrawal
  + 公司行动税前现金
  - 公司行动预扣税
  + 公司行动现金替代

当日证券数量
  = 前一快照证券数量
  + 当日买入数量
  - 当日卖出数量
  + 公司行动股份变化
```

证券按 `record_date` 的历史有效 ticker 解析为永久 `instrument_id`。账户、证券和每条记录币种必须一致；跨币种账单应按结算账户拆分导入。重复原始行、重复成交/资金流 external ID、数量或现金不守恒都会形成 blocking finding。

若文件全部是 `corporate_action`，系统使用独立实际结算模式：不要求 `balance` / `position`，不生成日终快照，也不与已经存在的正式快照冲突。每行必须唯一匹配一个 `awaiting_broker` entitlement：

1. 有 `entitlement_id` 时按账户、证券和状态严格校验。
2. 否则先按金额与股份唯一匹配，再按计划派付/交付日匹配。
3. 只有一个同账户同证券候选时允许带差异匹配。
4. 仍有多个候选时阻断，禁止猜测。

## 应用边界

应用在一个数据库事务中完成：

- 为成交生成带来源证据的历史 `OrderPlan`、`Order`、`Trade` 和交易现金流水；
- 为入金/出金生成历史 `CashMovement`；
- 为公司行动生成 `CorporateActionBrokerSettlement`、实际现金/股份事件和非外部本金现金流水；
- 为每个日期生成不可变组合、账户、持仓和正式 FX 账本快照；
- 保存物化对象 ID、人工理由、审查版本、操作人和审计日志。

以下边界不可绕过：

- 不修改当前 `Account.cash_balance`、`Account.available_cash` 或当前 `Position`；
- 不覆盖同组合同日期已经存在的正式账本快照；
- 不创建虚构的策略归属或税务 lot；
- 不接受 `blocked` 批次；
- 已应用批次不可驳回；审查版本变化时必须刷新后重试。
- 公司行动差异会启用账户级 `reconciliation_block`；人工接受实际结果也必须等待完整账户对账后解除。

## 示例

下例表示首日空仓，次日以 10 元买入 100 份并支付 5 元佣金：

```csv
record_type,record_date,currency,external_id,traded_at,cash_flow_type,market,symbol,side,quantity,available_quantity,price,average_cost,last_price,market_value,commission,tax,other_fee,amount,cash_balance,available_cash
balance,2026-01-02,CNY,,,,,,,,,,,,,,,,,10000,10000
balance,2026-01-05,CNY,,,,,,,,,,,,,,,,,8995,8995
position,2026-01-05,CNY,,,,CN,510300.SH,,100,100,,10,10,1000,,,,,,,
trade,2026-01-05,CNY,execution-001,2026-01-05T10:15:00+08:00,,CN,510300.SH,buy,100,,10,,,,5,0,0,,,
```

仅导入一笔券商实际公司行动：

```csv
record_type,record_date,currency,external_id,market,symbol,corporate_action_type,entitlement_id,gross_cash_amount,tax,cash_in_lieu,share_quantity_delta
corporate_action,2026-01-06,CNY,ca-transaction-001,CN,510300.SH,dividend_and_stock,entitlement-uuid,100.00,20.00,0,200
```

券商把零股折为现金时，`share_quantity_delta` 写实际整股，`cash_in_lieu` 写实际现金。系统允许小于一股的预期差额由该组合无差异结算，但不会自行推断现金替代价格。

现金并购、强制赎回或退市现金结算必须先存在
`corporate_action_type=terminal_cash_settlement` 的权威条款 entitlement。实际账单行把
`share_quantity_delta` 写为登记数量的全量负数，`gross_cash_amount` / `tax` 写券商原始值，
`cash_in_lieu` 必须为零。终止结算不会套用“小于一股差额 + 现金替代”的宽容规则；任何数量或
现金差异都进入人工核对。

## API

- `GET /api/v1/broker-statement-imports/template`：下载标准模板和当前说明。
- `POST /api/v1/broker-statement-imports`：解析、校验并持久化待审证据。
- `POST /api/v1/broker-statement-imports/ibkr-flex-corporate-actions`：遗留离线入口，
  把 IBKR Flex 历史 XML/分段 CSV 转换为待审公司行动实际结算；原始正文不持久化。
- `POST /api/v1/broker-statement-imports/futu-opend-cash-flow/preview`：遗留离线入口，
  受限读取富途 OpenD 历史资金流水文件，返回可由操作人标记的 `cashflow_id`。
- `POST /api/v1/broker-statement-imports/futu-opend-cash-dividends`：遗留离线入口，把显式选择的
  税前股息/预扣税流水绑定到唯一待结算纯现金 entitlement。
- `GET /api/v1/broker-statement-imports`：列出当前用户批次，可按 `portfolio_id` 过滤。
- `GET /api/v1/broker-statement-imports/{id}`：读取批次和逐行证据。
- `POST /api/v1/broker-statement-imports/{id}/apply`：按乐观审查版本应用。
- `POST /api/v1/broker-statement-imports/{id}/reject`：按乐观审查版本驳回。
- `POST /api/v1/corporate-actions/broker-settlements/{id}/resolve`：接受实际结果或保留券商更正待办。

读取接口要求登录并按用户隔离；创建、应用和驳回额外要求 `admin` 或 `trader`。
