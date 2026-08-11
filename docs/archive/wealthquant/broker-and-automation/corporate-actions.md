# 公司行动与复权运行手册

类型：运维手册
状态：维护中
最后核验：2026-07-25
权威范围：公司行动权益生成、模拟账本入账、券商预期核对、价格复权口径和异常处置

## 目标与边界

公司行动必须同时满足“不会漏记”和“不会重复记账”。WealthOS 把原始可成交价格、研究复权价格和现金/证券账本分开：

- `raw` 是交易、持仓估值、事件回测和账本的唯一成交价格事实；
- `qfq`、`hfq` 只用于研究、风险或展示，不直接修改账户现金和证券数量；
- simulated 账户可按公司行动事件修改现金和持仓；
- paper/真实券商账户以券商快照和账单为最终事实，内部权益只作为预期，不抢先改写余额；
- 缺少登记日账本、公告修订冲突、非整股现金替代或持仓批次不守恒时失败关闭。

当前政策版本为 `raw-corporate-action-ledger-v1`，价格转换政策为 `explicit-raw-qfq-hfq-v1`。
证券身份事件使用 `instrument-lifecycle-symbol-change-v1` 语义；组合决策冻结模型为
`corporate-action-state-v2`。

## 价格口径

| 模式 | 公式 | 用途 | 公司行动事件 |
| --- | --- | --- | --- |
| `raw` | `raw_price` | 成交、账本、事件回测、真实估值 | 必须处理 |
| `qfq` | `raw_price × factor / end_date_factor` | 区间研究、可比走势图 | 不得再次处理 |
| `hfq` | `raw_price × factor` | 长历史累计收益研究 | 不得再次处理 |

`qfq` 的锚点是本次查询区间最后一个交易日的因子，因此改变 `end` 会改变历史前复权价格。`qfq/hfq` 默认解析 `cn_a_adj_factors/research` Release，也可显式选择 production alias 或该 alias 下的具体 Snapshot；存在 Release 时经 DuckDB 读取并与点时热投影双读，响应保留 Snapshot/Release 和匹配状态。尚无 Release 的迁移环境显式标记 `legacy_hot_projection`。缺少任一返回交易日的正复权因子、Snapshot 覆盖不足或双读漂移时接口返回 `409`，不会把缺失日静默降为原始价格。

日度绩效使用 `raw_close_plus_corporate_action_ledger`，不会直接用 `qfq/hfq` 计算账户收益。重建时仍会冻结 `cn_a_adj_factors/production` 与 `cn_a_corporate_actions/production`：前者证明原始价格未被隐式复权，后者证明 entitlement 的上游来源版本；实际现金、股份和成本基础只来自不可变公司行动账本。两类 Snapshot 均与点时热投影双读，漂移时绩效失败关闭，引用与 hash 写入 `PerformanceDaily.data_lineage`。

## 权益与事件

`CorporateActionEntitlement` 按“公司行动版本 + 账户”唯一，冻结：

- provider 事件、`source_hash` 和永久 `instrument_id`；
- record/ex/payable/share delivery 日期；
- 登记日组合、账户、持仓和 FIFO 批次快照；
- 登记数量、税前现金、估算税额、税后现金和有符号证券数量变化；
- 自动模拟或等待券商的执行模式、输入哈希和处理证据。

`CorporateActionLedgerEvent` 依次记录 `cash_accrual`、`share_accrual`、`cash_payment` 和 `share_delivery`。证券终止现金结算使用独立的 `terminal_settlement_accrual` 与 `terminal_cash_settlement`，一个实际事件同时保存全量负股份变化和税后现金。券商实际结果另记 `broker_cash_settlement`、`broker_share_settlement`，不会把分红、现金替代或证券处置款伪装成外部入金。同一权益和事件类型唯一，任务重试不会重复派息、送股或注销证券。实际晚到处理以处理日写现金流水和数量事件，原计划派付日保留在证据中。

`CorporateActionBrokerSettlement` 冻结券商唯一 transaction ID、账单/源行哈希、实际税前现金、预扣税、现金替代、股份变化、匹配依据和逐字段差异。单条实际结算只能绑定一个 entitlement；同一券商事件和同一 entitlement 都不能重复物化。

正向送转增加数量、降低单位成本但保持批次总成本基础不变；并股以负数量调整减少批次数量、提高单位成本并保持成本基础不变。simulated A 股、港股产生非整股时失败关闭；券商账户保留小数预期，等待实际整股与现金替代组合。

### 证券终止现金结算

主数据中的 `delisted_on` 只关闭交易资格和 ticker 有效期，不代表账户已经收到现金。现金并购、强制赎回或退市清算必须先在“交易 → 持仓”登记权威条款，或通过受支持的数据 adapter 写入完全等价的不可变事实。

登记 API：

```http
POST /api/v1/corporate-actions/terminal-cash-settlements
Authorization: Bearer <admin-or-trader-token>
Content-Type: application/json

{
  "market": "CN_A",
  "symbol": "600000.SH",
  "action_reason": "cash_merger",
  "record_date": "2026-07-18",
  "effective_date": "2026-07-20",
  "settlement_date": "2026-07-22",
  "currency": "CNY",
  "gross_cash_per_share": "12.00",
  "net_cash_per_share": "11.50",
  "source_authority": "上海证券交易所",
  "source_document_id": "公告编号",
  "source_reference": "https://www.sse.com.cn/disclosure/listedinfo/announcement/",
  "source_published_at": "2026-07-18T18:30:00+08:00",
  "confirm_authoritative_terms": true
}
```

生产使用时 `source_reference` 必须替换为真实权威原文。系统要求：

- 来源地址为不含账号密码的 HTTPS URL，发布时间必须带时区且不晚于登记时间；
- 登记日 ≤ 权益终止生效日 ≤ 现金结算日；
- 税前每股现金大于零，`0 ≤ 税后金额 ≤ 税前金额`，币种与证券市场一致；
- 相同“发布机构 + 文件编号 + 完整条款”幂等复用；同一文件编号不能绑定其他证券；
- 没有精确登记日账本、当前持仓或 FIFO 批次已变化、存在冻结/订单预留数量时不自动结算；
- simulated 成功后 `Position` 归零，批次保持原始数量和单位成本作为历史事实，只把剩余数量/成本归零并标为 `closed`；每批次另存 `cost_basis_released`、`cash_proceeds` 和 `realized_pnl`；
- 券商账户不改当前余额或持仓，必须由完整券商账单中的实际现金与全量负股份变化核销。

该模式借鉴 LEAN 把 delisting 作为独立稀疏事件、从可交易 universe 移除证券的边界，但不采用其按行情强制平仓作为真实账户现金事实；每股现金权利必须来自交易所/监管披露或券商原始结算。参考 [QuantConnect 公司行动与退市事件](https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/us-equity/corporate-actions)。

### 证券代码变更

证券代码变更是全局主数据操作，只允许管理员依据交易所、监管机构或发行人的权威文件登记：

- 当前市场和代码、新代码、生效日；
- 权威机构、不可复用的文件编号；
- 无用户名/密码的 HTTPS 原文；
- 带时区的公开时间；
- `confirm_authoritative_terms=true` 显式确认。

登记不会覆盖来源事实，而是生成不可变 `CorporateAction` 和独立应用状态：

| 状态 | 含义 | 操作 |
| --- | --- | --- |
| `scheduled` | 条款已确认，尚未到生效日 | 等待工作日 06:35 自动处理 |
| `blocked` | 到期但不能安全切换身份 | 处理质量问题和活动订单后受控重试 |
| `applied` | 新旧 ticker 有效期和当前状态已原子更新 | 抽查身份、持仓、计划失效和审计 |

应用始终保持 `Instrument.id` 不变。旧 ticker 的 `valid_to` 为生效日前一日，新 ticker
的 `valid_from` 为生效日；当前 `Position.symbol` 随主数据更新。`draft`、`risk_checked`
或 `approved` 且没有执行订单的计划会拒绝，因为其行情和风控证据已过期。已有订单、成交、
已提交计划和历史行情继续保留当时的 market/symbol 快照。

`pending_submit`、`submitted`、`partially_filled`、`cancel_pending` 任一活动订单都是硬阻断。
系统不会猜测券商是否已改代码，也不会在撤单请求发送后提前切换；必须先收到券商终态回报，
再重试身份事件。阻断会创建 `symbol_change_application_blocked` 关键质量问题。

## 日常运行

收盘任务在冻结当日账本和重建绩效前处理公司行动：

```text
选择截至处理日已知的 implemented 最新公告版本
  -> 读取精确登记日账本快照
  -> 按账户冻结 entitlement
  -> 记录除权日应收
  -> simulated 在实际处理日入账
  -> paper/券商账户进入 awaiting_broker
  -> 导入券商 actual corporate_action
  -> 唯一匹配预期并保存实际结算
  -> 有差异则启用 reconciliation_block
  -> 冻结当日账本
  -> 重建绩效
```

运维或受控客户端可显式触发：

```http
POST /api/v1/portfolios/{portfolio_id}/corporate-actions/process
Authorization: Bearer <token>
Content-Type: application/json

{"as_of":"2026-07-20"}
```

代码变更登记与重试示例：

```http
POST /api/v1/corporate-actions/symbol-changes
Authorization: Bearer <admin-token>
Content-Type: application/json

{
  "market": "CN_A",
  "current_symbol": "600000.SH",
  "new_symbol": "600001.SH",
  "effective_date": "2026-07-20",
  "source_authority": "上海证券交易所",
  "source_document_id": "SSE-2026-001",
  "source_reference": "https://www.sse.com.cn/disclosure/SSE-2026-001",
  "source_published_at": "2026-07-19T18:00:00+08:00",
  "confirm_authoritative_terms": true
}
```

```http
POST /api/v1/corporate-actions/instrument-lifecycle-events/process
Authorization: Bearer <admin-token>
Content-Type: application/json

{"as_of":"2026-07-20"}
```

应用状态通过 `GET /api/v1/corporate-actions/instrument-lifecycle-events?status=blocked`
读取。管理员日常也可在“证券详情 → 证券身份与代码历史”完成登记、查看状态和重试；
普通角色不会看到全局主数据写入口。禁止在数据库中直接更新 `Instrument.symbol`
绕过订单安全门和审计。

只允许处理今天或过去日期。读取结果使用：

```http
GET /api/v1/portfolios/{portfolio_id}/corporate-actions/entitlements
  ?account_id=<optional>
  &status=<optional>
  &limit=100
```

券商实际结果从“设置 → 交易接入 → 导入券商账单”进入。通用 CSV
只补公司行动时可以只有 `corporate_action` 行，不要求重复导入已有日终快照；
多候选时必须填写系统 `entitlement_id`。遗留 IBKR 历史文件可离线选择 Flex XML/分段 CSV，
以官方 `ActionID` 关联股息和预扣税。遗留富途历史文件可选择 OpenD 资金流水 CSV，把用户明确标记的
税前股息/预扣税 `cashflow_id` 绑定到唯一纯现金 entitlement，不解析备注猜证券。通用字段见
[券商账单导入](../../../reference/broker-statement-import.md)，IBKR 历史文件和恢复操作见
[IBKR Flex 公司行动导入](../../../operations/ibkr-flex-corporate-actions.md)，富途导出和选择规则见
[富途 OpenD 现金股息导入](../../../operations/futu-opend-cash-dividends.md)。两类入口都仅用于受审离线
事实迁移，不代表 IBKR 或富途的实时账户、订单或真实交易支持。

## 状态处置

| 状态 | 含义 | 操作 |
| --- | --- | --- |
| `awaiting_accrual` | 已冻结登记日权益，尚未到除权日 | 等待调度 |
| `accrued` | 已确认应收，尚未全部到账 | 核对计划日期和数据新鲜度 |
| `settled` | simulated 已入账，或券商实际结果已匹配/接受 | 抽查现金流水、批次成本、券商证据和绩效 |
| `awaiting_broker` | 内部只记录预期，未改真实账户 | 等待券商快照/账单并对账 |
| `reconciliation_required` | 自动处理无法证明守恒 | 停止自动修改，人工核对 |
| `superseded` | 未结算旧公告已被新修订替代 | 读取新权益版本 |

常见质量问题：

- `CORPORATE_ACTION_LEDGER_SNAPSHOT_MISSING`：补齐经审查的登记日历史账本；不能拿当前持仓倒推。
- `CORPORATE_ACTION_REVISION_AFTER_SETTLEMENT`：比较旧/新公告和已入账事实，形成调账决定；系统不会自动二次入账。
- `CORPORATE_ACTION_FRACTIONAL_CASH_IN_LIEU_REQUIRED`：等待券商现金替代或正式规则，不生成碎股。
- `CORPORATE_ACTION_TERMS_INVALID`：修复比例、税前税后金额或日期来源后以新不可变版本重跑。
- 持仓或批次在登记日至到账日发生变化：保留现场，使用券商实际结果人工核对。

券商实际值与预期的税前现金、预扣税、税后股息或股份超出容差时：

1. 实际事实和差异照常落为不可变证据，权益进入 `reconciliation_required`。
2. 系统以 `broker_type + portfolio + environment=*` 启用 `reconciliation_block`。
3. 交易持仓页展示预期/实际并允许记录“接受券商实际结果”或“等待券商更正”。
4. 接受实际值只关闭该笔权益差异，不会解除安全门；完整账户快照对账通过后才恢复提交。

人工处置 API：

```http
POST /api/v1/corporate-actions/broker-settlements/{settlement_id}/resolve
Authorization: Bearer <token>
Content-Type: application/json

{
  "expected_review_version": 0,
  "resolution": "accepted_actual",
  "reason": "已与券商原始报表及税务身份逐项核对，接受实际结果。"
}
```

## 验收

发布前至少验证：

1. 相同处理请求重放后现金、持仓、事件和批次分配不变。
2. 现金分红不进入 deposit/withdrawal，不污染 TWR 外部本金流。
3. 正向送转和整股并股前后 FIFO 总成本基础守恒。
4. paper/券商账户不会因内部预期提前改变现金或持仓。
5. `raw` 回测同时处理现金和数量；`qfq/hfq` 结果不再叠加公司行动。
6. 缺登记日快照、缺因子和公告修订冲突均失败关闭。
7. 交易持仓页可读出权益状态、现金、股份、日期和恢复入口。
8. 券商实际 transaction ID 重放不会重复结算；税额/股份差异会阻断提交。
9. 小于一股的预期可由“实际整股 + 现金替代”无差异结算。
10. 终止现金结算缺权威来源时不生成 entitlement；持仓/批次完全一致时全量注销，重放不重复入账。
11. 终止日无新行情时，绩效使用终止前最后一笔官方收盘价计算收盘到收盘损益，并冻结事件、批次分配和行情 ID。
12. 风险快照和再平衡建议冻结相同的公司行动状态哈希与事件 ID；新增权益、账本事件或券商结算后，旧建议批准与转单均失败关闭。
13. 券商零股现金替代只形成一次证券收益且外部本金流为零；已结算公告修订后重建绩效仍使用原事件 ID 和原账本结果。
14. 代码变更保持永久证券 ID；旧/new ticker 有效期不重叠，当前持仓同步，历史订单/成交代码不变。
15. 活动订单使代码变更失败关闭；订单终态后重试成功，并关闭对应质量问题。
16. 代码变更公告登记、阻断和应用任一状态变化都会改变风险/再平衡公司行动状态哈希，使旧决策失效。
17. 再平衡建议与订单计划同时保存公司行动数据产品 Snapshot/Release 和账户公司行动状态；前者证明来源事实，后者证明实际入账/结算状态。任一来源 Release 换代或双读漂移都必须阻断批准、转单或 production 提交，且不得把来源事件再次计入价格或账本。
18. 标准事件回测只能使用覆盖完整回测区间的公司行动 research Snapshot；显式历史 Snapshot 必须属于指定 research Release。Snapshot 与热投影不一致时停止回测，`raw` 事件账本只消费冻结行一次，`qfq/hfq` 研究价格不得再叠加公司行动。

遗留 IBKR Flex XML/分段 CSV 和富途 OpenD 纯现金股息 adapter 仅可离线核销历史事件；
权威终止现金结算可通过通用公司行动实际结果核销。WealthOS 不建设券商实时或写入
adapter；后续只读外部事实、跨市场税费和跨源校验的优先级以
[开发主计划](../../../project/wealth-os-development-plan.md)为准。
