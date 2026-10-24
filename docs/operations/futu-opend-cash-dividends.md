# 富途 OpenD 现金股息导入

类型：遗留离线导入手册
状态：兼容维护，不再扩展
最后核验：2026-08-11
计划引用更新：2026-09-12

> 本入口只用于迁移启用系统前的历史事实，不属于富途实时账户或真实交易支持。
> 禁止把它用于账户同步、订单提交、成交回报、影子运行或任何交易准入。
> WealthOS 永久不支持券商写接口或自动下单，边界见[产品边界](../overview/product-boundaries.md)。

本手册说明如何把已离线导出的富途 OpenD `get_acc_cash_flow` 历史账户资金流水作为现金股息和预扣税的外部实际证据，绑定到 WealthOS 已冻结的待结算权益。此入口只处理纯现金股息，不通过备注猜证券、不把内部预期冒充实际到账，也不保存原始 CSV 正文。

富途官方接口从 OpenD 9.1.5108 起提供账户资金流水，证券账户按清算日逐日查询；官方建议用稳定 `acc_id` 而不是可能变化的 `acc_index`。返回字段包括 `cashflow_id`、清算日、交收日、币种、类型、方向、金额和备注。模拟账户不支持该查询，同一账户 30 秒最多调用 20 次。字段和限制以[富途 OpenAPI 查询账户资金流水](https://openapi.futunn.com/futu-api-doc/trade/get-acc-cash-flow.html)为准。

## 适用边界

只有同时满足以下条件才使用本入口：

- 目标账本账户已有 `execution_mode=broker_expected`、`status=awaiting_broker` 的纯现金股息 entitlement；
- entitlement 的税前现金大于零且预期股份变化为零；
- 原始资金流水能分别证明税前股息正向入账和预扣税负向扣款；
- 所选行使用同一币种和同一交收日期；
- 调用 OpenD 时使用的真实 `acc_id` 可作为请求上下文保存。

以下情况失败关闭：

- 只有税后净额，无法分别证明税前金额和预扣税；
- 送股、以股代息、拆并股、零股现金替代或其他证券数量变化；
- 需要从 `cashflow_remark` 解析证券代码或从自然语言类型猜测税务含义；
- 模拟账户、不同币种或不同交收日的多笔流水混在一次结算中；
- cashflow ID 缺失、重复、不是正整数，或选择的 ID 不在原始文件中。

这些情况应等待更完整的券商报表，或使用经过核对的通用 `corporate_action` 契约；不得把系统估算税额写成券商实际值。

## 导出原始 CSV

在 WealthOS 外部、已按富途官方文档连接的 OpenD 环境中，逐个清算日导出目标历史交易业务账户。以下片段只展示离线文件导出边界，不构成 WealthOS 对连接地址、证券公司、账户权限或实时接入的支持：

```python
ret, data = trd_ctx.get_acc_cash_flow(
    clearing_date="2026-06-15",
    trd_env=TrdEnv.REAL,
    acc_id=281756457888247915,
)
if ret != RET_OK:
    raise RuntimeError(str(data))
data.to_csv("futu-opend-cash-flow-2026-06-15.csv", index=False)
```

CSV 必须保留以下官方列名：

```text
cashflow_id
clearing_date
settlement_date
currency
cashflow_type
cashflow_direction
cashflow_amount
cashflow_remark
```

允许保留 OpenD 新增的其他列；单文件最多 2,000,000 个字符和 5,000 条非空流水。文件使用 UTF-8，金额必须是有限十进制数，日期使用 `YYYY-MM-DD`。

## 页面操作

当前实现仍通过遗留页面“设置 → 交易接入 → 导入券商账单”进入。该名称只描述尚未迁移的
旧信息架构，不表示 WealthOS 提供券商连接或交易接入；页面只能接收用户已离线导出的
历史文件，不配置 OpenD 地址或凭证，也不提供账户同步、订单或自动执行动作。最终入口按
[开发计划](../project/wealth-os-development-plan.md)的组合外部事实轮次实施。

1. 进入上述当前遗留页面。
2. 选择“富途 OpenD 资金流水 CSV”和币种一致的账本账户。
3. 选择与历史文件来源一致的证据标签；它只描述离线文件来源，不是可执行环境，也不能
   选择 connector、凭证或订单模式。页面没有 `paper` 标签，因为富途官方不支持模拟账户
   资金流水，这同样不表示 WealthOS 支持富途实盘连接或下单。
4. 明确选择一笔“等待券商结算”的纯现金股息 entitlement。
5. 填写调用 OpenD 时使用的交易业务账户 `acc_id`。
6. 上传或粘贴原始 CSV，点击“读取原始资金流水”。
7. 对每个 `cashflow_id` 选择“忽略”“税前股息”或“预扣税”：
   - 税前股息必须是 `IN` 且金额大于零；
   - 预扣税必须是 `OUT` 且金额小于零；
   - 系统不会根据 `cashflow_type` 或 `cashflow_remark` 自动选择。
8. 点击“校验并生成预览”，核对税前现金、税额、净现金、交收日和 entitlement 匹配。
9. 由 `admin` 或 `trader` 填写至少 10 个字的复核理由后应用。

应用继续复用通用公司行动实际结算契约：生成不可变 `CorporateActionBrokerSettlement`、非外部本金现金流水和审计证据，不改写当前账户现金或持仓。实际值与预期不一致时启用对账阻断，必须走差异处置和完整账户快照对账。

## 证据与幂等

- `source_sha256` 对用户提交的原始字符串逐字计算；换行或内容变化会形成不同来源。
- 原始 CSV 正文只在请求期间解析，不写入数据库。
- 批次保存 adapter 版本、官方字段清单、源行数、所选 cashflow ID、选择角色、源行 JSON、请求上下文 `acc_id` 和“未解析备注”声明。
- 券商事件 ID由所选 cashflow ID 集合稳定生成；同一账户、券商和事件不能重复结算。
- 同一用户、账户和原始 SHA 会复用已有批次；同一幂等键不能指向另一份源文件。

官方返回行本身不重复携带 `acc_id`，因此系统不能像 IBKR Flex 那样从文件内反查账户。页面填写的 `acc_id` 会标记为 `account_identity_source=request_context`；操作人必须确认文件确实来自该账户。

## 常见失败与恢复

| 失败 | 含义 | 恢复 |
| --- | --- | --- |
| 缺少官方字段 | 文件不是 `get_acc_cash_flow` 原始 DataFrame 导出 | 重新从 OpenD 导出，不手工改列名 |
| 没有可选 entitlement | 账户尚未生成待券商结算的纯现金股息 | 先处理公司行动，或选择正确账户 |
| 股息不是正向 `IN` | 流水角色选错或源金额方向异常 | 回到预览重新标记，不修改原始金额 |
| 税款不是负向 `OUT` | 税款角色选错或券商只给净额 | 重新标记；若只有净额则停止导入 |
| 币种/交收日不一致 | 多个事件被错误合并 | 按单一事件拆分选择 |
| entitlement 已结算 | 同一权益已有实际结果 | 查看既有批次和 settlement，不重复导入 |
| 应用后出现差异 | 券商实际税额或净额与预期不同 | 保留阻断，按公司行动差异流程处置 |

API 和通用落账字段见[券商账单与公司行动实际结果导入](../reference/broker-statement-import.md)，差异恢复见[公司行动与复权](corporate-actions.md)。
