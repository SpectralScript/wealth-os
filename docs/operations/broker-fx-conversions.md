# IBKR 真实换汇与结算对账

类型：运行手册
状态：维护中
最后核验：2026-07-20

## 适用范围

本手册用于个人中低频投资中的 CNY、HKD、USD 结算现金补足。它覆盖 WealthQuant
生成换汇计划、人工批准、Broker Worker 调用 IBKR Client Portal、处理券商警告、匹配
CASH 成交和双币种 `settledcash`、最后写入内部双边现金账本的完整链路。

当前 adapter 只支持同一个 IBKR 外部多币种账户内的 currency conversion，不提供证券下单，
也不支持两个券商账户之间转账。实现依据为 IBKR 官方
[Client Portal Web API v1](https://ibkrcampus.com/campus/ibkr-api-page/cpapi-v1/) 和
[Currency Conversion 示例](https://ibkrcampus.com/campus/ibkr-quant-news/how-to-code-a-currency-conversion-order-in-the-web-api/)。
真实账户使用前必须自行确认账户权限、费用、税务和当地监管要求。

## 关键安全语义

- 券商接受订单不等于资金已结算。只有同一 `client_order_id` 的 CASH 成交与来源、目标币种
  `settledcash` 变化同时匹配，系统才写现金流水。
- API 进程不持有 connector token，也不直接访问 Gateway；只有独立 Broker Worker 可以调用
  connector。
- 提交前先预占 `estimated_source_debit`，但不修改 `cash_balance`。网络结果未知时保留预占，
  使用同一 `cOID` 查询恢复，禁止生成新 ID 盲目重试。
- IBKR 返回 reply 警告时进入 `confirmation_required`。用户只能确认当前 reply ID；connector
  不调用 warning suppression，新警告必须再次确认。
- 成交、settled cash 或内部基线不能一致对账时进入 `reconciliation_required`，保留预占并启用
  `reconciliation_block`，不得猜测性入账。
- production 同时要求全局交易开关、来源与目标币种绑定的有效 L2 准入、人工确认要求、无活动
  kill switch，并继续执行 Gateway 账户白名单和 session 校验。

## 账户建模

IBKR 在外部表现为一个多币种账户；WealthQuant 为了让风险、现金容量和绩效口径可解释，按币种
建立内部子账户。一个外部账户可以绑定同一组合中的多个内部账户，但每种币种只能绑定一次：

```text
IBKR DU1234567
  ├─ WealthQuant CNY brokerage account
  ├─ WealthQuant HKD brokerage account
  └─ WealthQuant USD brokerage account
```

两个换汇子账户必须：

1. 属于同一用户和组合；
2. 都为 `brokerage` 或 `paper`；
3. 绑定同一个启用中的 `BrokerConnection`；
4. 使用相同 `external_account_id`；
5. 连接类型为 `ibkr`，并声明：

```json
{
  "account_snapshot": true,
  "account_snapshot_pull": true,
  "fx_conversion": true,
  "multi_currency_ledger": true
}
```

不要为同一个 IBKR 账户伪造多个 external account ID，也不要把不同 IBKR 账户映射成币种子账户。

## 提交和结算流程

```text
换汇计划 draft
  -> 人工批准 approved
  -> 预占预计来源现金 pending_submission
  -> IBKR 接受 submitted
       └─ 券商警告 confirmation_required
            -> 人工确认 confirmation_pending
  -> CASH 成交但 settledcash 未完整变化 awaiting_settlement
  -> 成交 + 双币种 settledcash 对账
       ├─ 一致：写 fx_debit / fx_credit，settled
       └─ 不一致：reconciliation_required + 安全阻断
```

connector 提交前读取 `/portfolio/{accountId}/ledger`，要求来源和目标币种的实际
`settledcash` 与内部基线一致。随后通过 `/iserver/currency/pairs` 解析准确货币对和 conid，
向 `/iserver/account/{accountId}/orders` 发送 `MKT`、`BUY` 目标币种、
`isCcyConv=true`、`fxQty=<来源币种金额>` 和稳定 `cOID`。状态轮询读取活动订单、最近成交和
ledger，只接受 `sec_type=CASH`、订单引用和货币对均匹配的成交。

结算对账比较：

- CASH 成交的目标币种数量与目标 `settledcash` 增量；
- CASH 成交的来源名义金额与计划卖出金额；
- 来源 `settledcash` 减量与成交名义金额加实际费用；
- 内部 `cash_balance` 是否仍等于提交前基线。

全部通过后，系统以实际 ledger 差额计算来源扣款、目标入账、实际费率与费用，并创建一次性
`FxConversionExecution` 和双边 `CashMovement`。结算后必须重新计算再平衡建议；旧建议不会
直接转成证券订单。

## 环境配置

先按 [IBKR Connector 手册](ibkr-connector.md)启动 Client Portal Gateway 并完成登录。换汇要求：

```dotenv
IBKR_CONNECTOR_INCLUDE_BROKERAGE_DATA=true
IBKR_CONNECTOR_ALLOWED_ACCOUNTS=["DU1234567"]
IBKR_CONNECTOR_INTERNAL_TOKEN=<至少 32 位的独立 token>
BROKER_CONNECTOR_ENDPOINTS={"<connection-id>":"http://ibkr-connector:8091"}
BROKER_CONNECTOR_TOKENS={"<connection-id>":"<相同 token>"}
BROKER_FX_SCAN_INTERVAL_SECONDS=15
BROKER_LIVE_TRADING_ENABLED=false
```

`BROKER_LIVE_TRADING_ENABLED` 默认必须保持 `false`。进行受控 paper 演练时，在已确认 connector
白名单、账户绑定、Gateway session 和 kill switch 后临时开启；production 还必须完成两个币种
绑定的 L2 准入。staging/production connector endpoint 必须使用 HTTPS。

启动或重启：

```bash
./scripts/wealth-quant development up --profile ibkr \
  ibkr-connector broker-worker broker-scheduler
./scripts/wealth-quant development logs broker-worker broker-scheduler
```

IBKR 个人 Client Portal Gateway 通常需要每日重新认证。session 未认证时 connector 必须失败关闭，
不要通过保存用户名、密码或 2FA secret 绕过登录。

## 日常使用

1. 在设置中心确认两个币种子账户最近对账通过，未显示安全阻断。
2. 在再平衡工作台生成换汇计划，核对币种路径、正式参考汇率、点差、费用和来源现金。
3. 批准计划后点击“提交 IBKR 换汇”。此时仅预占资金。
4. 若出现 IBKR 警告，逐字核对其业务含义后点击“确认并继续”；不理解时停止并在 IBKR 端处理。
5. 等待“已核验结算”。不要因为 IBKR 页面已显示 Fill 就手工修改内部现金。
6. 结算完成后重新计算再平衡，再审查新的证券建议。

## 状态处置

| 状态 | 含义 | 操作 |
| --- | --- | --- |
| `pending_submission` | Worker 尚未提交 | 检查 Worker；不要重复点击 |
| `submission_unknown` | 请求可能已到券商但响应丢失 | 恢复 Gateway，按相同 `cOID` 查询；禁止创建新订单 |
| `confirmation_required` | IBKR 返回当前 reply 警告 | 人工核对并显式确认或停止 |
| `submitted` | 券商已接受，尚未证明结算 | 等待轮询，不手工入账 |
| `awaiting_settlement` | 已成交但 ledger 尚未完整结算 | 等待结算周期并保持预占 |
| `reconciliation_required` | 成交、ledger 或内部基线不一致 | 保留现场，启用阻断，人工对账 |
| `failed` | 券商明确拒绝或取消 | 核对券商端无成交后再处理预占和新计划 |
| `settled` | 成交和双币种 settled cash 均已核验 | 重新计算再平衡 |

## 故障恢复

处理 `submission_unknown` 时，先在 IBKR 查询 `client_order_id`，不得更换 ID 重提。处理
`reconciliation_required` 时至少保存：

- plan、submission、connection 和掩码后的 external account ID；
- `client_order_id`、broker order ID、execution ID；
- baseline/latest ledger、CASH 成交、费用和时间；
- Broker Worker 日志、Gateway 版本和 session 状态；
- IBKR 账户活动导出或账单证据。

确认实际事实后通过正式对账流程关闭差异；不要直接改数据库、删除事件或手工释放预占。恢复提交前
必须重新取得完整快照并确认 `reconciliation_block` 已由完整对账解除。

## 发布与演练

```bash
apps/api/.venv/bin/python -m pytest -q \
  apps/api/tests/test_broker_fx_conversions.py \
  apps/api/tests/test_ibkr_connector.py \
  apps/api/tests/test_broker_accounts.py
npm_config_cache=/tmp/wealthquant-npm-cache npm exec --workspace web -- \
  vitest run src/features/trading/trading-rebalance-panel.test.tsx
bash scripts/tests/test_compose_config.sh
```

代码测试使用契约级 IBKR 响应，不等于真实账户验收。正式启用前至少完成 paper 的正常成交、reply
警告、响应丢失恢复、成交后延迟结算、ledger 不一致和 session 失效演练；production 还需完成实际
账户影子证据、金额/时段准入、紧急停止和人工回退记录。
