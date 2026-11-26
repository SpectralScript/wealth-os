# IBKR Flex 公司行动导入

类型：遗留离线导入手册
状态：兼容维护，不再扩展
最后核验：2026-08-11
计划引用更新：2026-09-12
权威范围：IBKR 历史 Flex 文件的离线导入、字段映射、人工审查和失败恢复

> 本入口只用于迁移启用系统前的历史事实，不属于 IBKR 实时账户或真实交易支持。
> 禁止把它用于账户同步、订单提交、成交回报、影子运行或任何交易准入。
> WealthOS 永久不支持券商写接口或自动下单，边界见[产品边界](../overview/product-boundaries.md)。

## 适用范围

本流程把离线 IBKR 历史文件中已发生的股息、预扣税、现金替代和拆并股转换为 WealthOS
的券商公司行动实际结算。它复用通用 `CorporateActionBrokerSettlement`
审查与对账，不是独立账本，也不会把内部预期直接当成券商事实。

首版支持：

| IBKR `Type` | 含义 | 标准化结果 |
| --- | --- | --- |
| `CD` | Cash Dividend | `cash_dividend`，现金额来自 Cash Transactions |
| `SD` | Stock Dividend | `stock_dividend`，股份来自 `Quantity` |
| `CS` / `FS` / `FI` | Contract / Forward / Issue Forward Split | `split` |
| `RS` | Reverse Split | `reverse_split`，股份变化应为有符号数量 |
| `CA` | Contract Soulte / cash settlement | `cash_in_lieu`，金额取正数 `Proceeds`、`Amount` 或 `Value` |
| 同一 `ActionID` 的多种受支持类型 | 组合事件 | `mixed` |

合并、分拆上市、换股、代码变更、权利发行、主动选择、到期、无价值退市等其他
`Type` 当前全部失败关闭。适配器不会解析 `Description` 猜测类型，也不会自行推断现金替代价格。

## 准备历史 Flex 文件

在 Client Portal 的 Reports → Flex Queries 中新建或编辑 Activity Flex Query：

1. 只选择一个 Account ID；多账户应分别导出。
2. 同时启用 `Corporate Actions` 和 `Cash Transactions` 两个 section。
3. 输出选择 XML，或 IBKR 的分段 CSV。文件必须先在 WealthOS 外部完成导出，再作为离线证据上传。
4. `Corporate Actions` 至少选择：
   - `Account ID`
   - `Currency`
   - `Symbol`
   - `Conid`
   - `Report Date` 或 `Date/Time`
   - `ActionID`
   - `Type`
   - `Transaction ID`
   - `Quantity`
   - `Amount`
   - `Proceeds`
   - `Value`
5. `Cash Transactions` 至少选择：
   - `Account ID`
   - `Currency`
   - `Symbol`
   - `Conid`
   - `Date/Time`
   - `ActionID`
   - `Type`
   - `Amount`
   - `Trade ID`

`ActionID` 是关联公司行动、股息和预扣税的正式键。即使同一证券同日只有一笔事件，
也不能省略后让系统按描述或日期猜测。

官方字段语义以 [Corporate Actions - Flex Statement][ibkr-corporate-actions]、
[Cash Transactions - Flex Statement][ibkr-cash-transactions] 为准。IBKR
在 2022 年加入 `ActionID` 用于关联公司行动、股息、股息应计和预扣税，见
[Statements & Reports 2022 Release Notes][ibkr-action-id]。

## 导入

当前实现仍在遗留页面“设置 → 交易接入”中提供“导入券商账单”。该名称只描述尚未迁移的
旧信息架构，不表示 WealthOS 提供券商连接或交易接入；页面只能接收用户已离线导出的
历史文件，不配置 IBKR 登录、凭证或实时连接，也不提供订单动作。最终入口按
[开发计划](../project/wealth-os-development-plan.md)的组合外部事实轮次实施。

1. 选择 `IBKR Flex 原生 XML` 或 `IBKR Flex 原生分段 CSV`。
2. 选择与内部证券身份一致的市场；一个文件只归属一个市场。
3. 选择目标账本账户和历史文件来源证据标签。当前兼容值为 `historical_import`、`paper`
   或 `live`，只描述文件来自哪类外部账户环境，不是 WealthOS 可执行环境；该字段不能选择
   connector、凭证、路由、调度或下单模式。
4. 填写 IBKR Account ID。该字段虽允许省略，但日常流程应填写，使请求与文件账户严格核对。
5. 上传文件或粘贴原文，点击“校验并生成预览”。
6. 核对文件、期间、币种、税前现金、预扣税、现金替代、股份和源行。
7. 只有 `review` 批次可以填写至少 10 个字的理由后应用。

API 等价请求：

```http
POST /api/v1/broker-statement-imports/ibkr-flex-corporate-actions
Authorization: Bearer <token>
Content-Type: application/json

{
  "portfolio_id": "<portfolio-id>",
  "account_id": "<account-id>",
  "market": "US",
  "environment": "paper",
  "external_account_id": "U1234567",
  "entitlement_id": null,
  "content_format": "xml",
  "source_file_name": "activity-flex-2026-07-20.xml",
  "content": "<FlexQueryResponse>...</FlexQueryResponse>",
  "idempotency_key": "ibkr-flex-20260720-U1234567"
}
```

请求中的 `environment=paper` 同样只是离线文件来源证据。它不会装配 IBKR connector、
读取券商凭证、连接账户或触发任何订单行为。

若文件只对应一笔明确的 WealthOS entitlement，可填写 `entitlement_id`；
多笔事件文件禁止共用一个 entitlement ID。通常应留空，由系统按账户、永久证券身份、
金额/股份和计划日期唯一匹配。

## 金额与数量映射

适配器按 `Account ID + Currency + ActionID` 聚合，并要求组内 `Conid`/`Symbol`
和日期一致：

```text
actual_gross_cash
  = Cash Transactions 中 Type=Dividends 的正数 Amount 合计

actual_tax
  = Cash Transactions 中 Type=Withholding Tax 的负数 Amount 绝对值合计

actual_net_cash
  = actual_gross_cash - actual_tax

actual_cash_in_lieu
  = Corporate Actions 中 Type=CA 的正数现金值合计

actual_share_quantity
  = Corporate Actions 中 SD/CS/FS/FI/RS 的有符号 Quantity 合计
```

`Dividends` 不能当成税后净额后再加回预扣税。IBKR 的现金报表把股息与
Foreign Tax Withholding 分成两条现金交易；内部净现金由两条事实相减得到。

事件级外部标识为 `ibkr-action:<ActionID>`；原始 `Transaction ID`、`Trade ID`、
`ActionID`、`Conid` 和两类 section 的字段都保存在标准化源行证据中。

## 安全、幂等与隐私

- 请求正文最多 2,000,000 个字符，单批最多 5,000 条源记录。
- XML 禁止 `DOCTYPE` 和 `ENTITY`，格式或字段异常直接返回 `400`。
- 文件必须且只能包含一个 Account ID；填写的外部账户不一致时拒绝。
- 原始文件正文不持久化；系统保存规范化后的受限源行、原始正文 SHA-256、adapter
  版本、输入格式、账户、市场和行数。
- 同一用户、内部账户和原始正文 SHA-256 只生成一个批次；重复幂等键必须指向同一来源。
- 通用 `/broker-statement-imports` 端点不能自行声明 IBKR Flex 来源；只有专用
  adapter 端点能产生 `ibkr-flex-corporate-actions-v1`。
- 导入应用前不修改账本；应用后也不会覆盖当前 `Account` 或 `Position`。
- 有金额或股份差异时照常保留实际事实并启用 `reconciliation_block`；人工接受实际值
  不能解除安全门，仍需完整账户快照对账。

## 失败恢复

| 错误 | 原因 | 处理 |
| --- | --- | --- |
| 缺少 `Action ID` | Flex 查询未选择关联字段 | 修改查询字段并重新导出 |
| Cash Dividend 缺少 `Dividends` | 只导出了 Corporate Actions | 同时加入 Cash Transactions |
| 现金交易缺少 Corporate Action | 日期范围或 section 不完整 | 用相同范围重新生成完整报表 |
| 同一 Action ID 的证券或日期不一致 | 来源异常或跨事件混合 | 在 IBKR 原始报表核对，不人工拼接 |
| 不支持的 `Type` | 当前没有可证明的标准化规则 | 保留失败批次，使用通用受审 CSV 或等待 adapter 扩展 |
| 多笔事件共用 `entitlement_id` | 请求粒度错误 | 清空 ID 让系统唯一匹配，或按事件拆文件 |
| 批次 `blocked` | 证券、币种、金额或 entitlement 无法唯一核对 | 修正源或内部预期后创建新批次；旧批次保留证据 |

不要手改原始 Flex 文件来“让校验通过”。需要人工修正时，保留原文件和失败哈希，
另建通用 `corporate_action` 受审文件并在审查理由中写明来源差异。

[ibkr-corporate-actions]: https://www.ibkrguides.com/reportingreference/reportguide/corporate%20actionsfq.htm
[ibkr-cash-transactions]: https://www.ibkrguides.com/reportingreference/reportguide/cash%20transactionsfq.htm
[ibkr-action-id]: https://www.ibkrguides.com/releasenotes/statements-and-reports/sr-2022.htm
