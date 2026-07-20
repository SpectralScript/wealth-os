# IBKR Client Portal Connector 与有限实盘准入手册

类型：运行手册
状态：维护中
最后核验：2026-07-18

## 适用范围

本手册用于把个人 IBKR 账户接入 WealthQuant，完成账户、现金、持仓、活动订单和最近成交的标准化对账，并积累有限实盘准入证据。证券交易仍保持只读；同一外部多币种账户内的受控 currency conversion 已通过独立 Broker Worker 接入，操作见[IBKR 真实换汇与结算对账](broker-fx-conversions.md)。

首个具体实现使用 IBKR Client Portal Gateway。IBKR 官方要求个人客户在运行 Gateway 的同一台机器上通过浏览器登录并完成双因素认证；Web API 访问需要已注资的 IBKR Pro 账户，建议先使用独立 paper 用户验证。相关限制以 [IBKR Client Portal API](https://ibkrcampus.com/campus/ibkr-api-page/cpapi-v1/) 和 [IBKR Web API 文档](https://ibkrcampus.com/campus/ibkr-api-page/webapi-doc/) 为准。

## 安全边界

- connector 只暴露健康、账户快照和固定 schema 的换汇提交/确认/状态接口，不暴露证券下单、撤单或任意上游代理接口。
- 每个 connector 使用至少 32 位的独立 Bearer token 和显式账户白名单。核心系统的 `BROKER_CONNECTOR_TOKENS[connection_id]` 必须与 connector token 一致。
- connector 不接收 `DATABASE_URL`、JWT secret、券商凭证主密钥、Redis 或对象存储凭证。
- 核心系统不保存 IBKR 用户名、密码或双因素认证信息；登录会话只存在于本机 Client Portal Gateway。
- connector 返回内部 `BrokerAccountSnapshotCreate`，`raw_payload` 只保留 provider、账户、数量、会话和 paper 标识等元数据，不保存完整券商响应。
- 上游 TLS 证书校验只能对 `127.0.0.1`、`localhost`、`::1` 或 Docker Desktop 的 `host.docker.internal` 关闭。跨主机连接必须验证 TLS。
- 任意网络、认证、内容类型、响应大小、schema、账户、资产类型、币种或空头持仓不确定性都 fail-closed。

## 两种快照模式

### 组合只读模式

`IBKR_CONNECTOR_INCLUDE_BROKERAGE_DATA=false` 时读取：

- `/portfolio/accounts`
- `/portfolio/{accountId}/ledger`
- `/portfolio2/{accountId}/positions`
- `/trsrv/secdef`

该模式只声明 `cash=true`、`positions=true`；订单和成交明确标记为未覆盖。它可用于最早期的账户映射和数据核对，但不能计入 20 个交易日的完整影子运行。

### 完整影子模式

`IBKR_CONNECTOR_INCLUDE_BROKERAGE_DATA=true` 时，在组合只读基础上验证 brokerage session，并读取：

- `/iserver/auth/status`
- `/iserver/accounts`
- `/iserver/account/orders`
- `/iserver/account/trades?days=7`

只有 session 已认证、目标账户可访问且全部响应可安全标准化时，才声明现金、持仓、订单和成交完整覆盖。IBKR 的订单查询存在速率限制，成交查询最多覆盖最近 7 日；当前 Worker 按日或更低频运行，不应把 connector 用作行情轮询器。

当前安全支持范围为 CN/HK/US 股票、非负持仓、单一账户币种且最多 100 个持仓。期权、期货、外汇、债券、空头或跨币种持仓会明确拒绝，不做猜测性映射。

## 本地启动

1. 按 IBKR 官方说明在本机启动 Client Portal Gateway，使用 paper 用户登录并完成 2FA。
2. 复制 `.env.development.example` 为本地环境文件，至少设置：

```dotenv
IBKR_CONNECTOR_INTERNAL_TOKEN=<至少 32 位的随机 token>
IBKR_CONNECTOR_ALLOWED_ACCOUNTS=["DU1234567"]
IBKR_CONNECTOR_UPSTREAM_BASE_URL=https://host.docker.internal:5000/v1/api
IBKR_CONNECTOR_VERIFY_UPSTREAM_TLS=false
IBKR_CONNECTOR_INCLUDE_BROKERAGE_DATA=false
```

3. 启动独立 connector：

```bash
./scripts/wealth-quant development up --profile ibkr ibkr-connector
curl http://127.0.0.1:8091/health
```

4. 使用相同 token 验证白名单账户快照：

```bash
curl \
  -H "Authorization: Bearer ${IBKR_CONNECTOR_INTERNAL_TOKEN}" \
  http://127.0.0.1:8091/v1/accounts/DU1234567/snapshot
```

5. 在数据库中建立 `BrokerConnection` 与 `BrokerAccountBinding`，只读连接能力至少声明：

```json
{
  "account_snapshot": true,
  "account_snapshot_pull": true,
  "shadow_mode": true
}
```

需要使用换汇时，同一 IBKR 外部账户可绑定同一组合中的多个币种子账户，连接还必须声明
`fx_conversion=true` 和 `multi_currency_ledger=true`。具体边界和建模方式见
[真实换汇手册](broker-fx-conversions.md)。

6. 把 connection ID 映射到 connector。Docker 网络内可使用：

```dotenv
BROKER_CONNECTOR_ENDPOINTS={"<connection-id>":"http://ibkr-connector:8091"}
BROKER_CONNECTOR_TOKENS={"<connection-id>":"<与 connector 相同的 token>"}
```

development 允许内部 HTTP；staging/production 的核心配置强制 connector endpoint 使用 HTTPS。

## 从只读到影子运行

按以下顺序推进，不得跳级：

1. paper + 组合只读模式核对账户号、币种、现金和每个持仓。
2. 在 paper 账户启用完整影子模式，确认 brokerage session、活动订单和 7 日成交账单。
3. 验证 Gateway 重启、2FA 失效、超时、非 JSON、超限、未知证券、空头和跨币种时均生成 `broker_snapshot_pull_failed` 或正式对账差异。
4. 切到 production 只读连接；证券订单仍不设置写入 adapter。
5. 每个正式交易日由 Broker Worker 拉取完整快照并自动生成 `BrokerShadowObservation`。
6. 设置中心的“实盘准入”按市场正式日历取每个交易日最后一次观察；只有连续窗口内至少 20 日全部 `passed` 且覆盖完整，才显示批准表单。

部分覆盖、缺失交易日、对账失败、过期快照或非 production 连接都不能形成准入。

## 有限实盘准入

当前账户级 L2 准入门用于证券订单和 production 换汇的共同外层安全边界。管理员批准时必须冻结：

- production 账户绑定和市场；
- 一个或多个启用中的具体策略版本；
- 标的白名单；
- 单笔和单日名义金额上限；
- IANA 时区与允许提交时段；
- 最少 20 个正式交易日证据；
- 批准依据和到期时间；
- `requires_manual_confirmation=true`。

证券真实提交会重新检查准入未吊销/未过期、账户与策略 lineage、标的、市场、金额、当地时段、当日累计金额和最新完整快照。production 换汇要求来源与目标两个币种绑定都具有未过期且要求人工确认的准入，并在提交前读取实际多币种 ledger。全局 `BROKER_LIVE_TRADING_ENABLED=true` 不能绕过账户准入。

证券写入 adapter 仍未实现。换汇 adapter 也必须先完成独立评审、paper 故障演练和实际账户证据才可进入 production；在此之前保持总开关关闭。若 connector 或会话异常，用户应退化为建议单并在券商端手工处理。

## 吊销与故障处置

出现以下任一情况立即吊销准入并启用相应紧急停止：

- Gateway session 失效、账户权限变化或 2FA 异常；
- 快照缺失、延迟、覆盖不完整或对账出现阻断差异；
- 策略版本被暂停、标的或金额需要扩围；
- connector token、主机或网络边界疑似泄露；
- IBKR 接口行为或 schema 变化；
- 订单状态无法确认。

吊销通过设置中心或 `POST /api/v1/brokers/live-admissions/{id}/revoke` 完成，原因至少 10 个字符。吊销立即生效且不可由全局开关覆盖。恢复必须重新取得完整快照、关闭差异，并创建新版本准入；不要复用已吊销记录。

## 发布检查

```bash
./scripts/wealth-quant development config --profile ibkr
apps/api/.venv/bin/python -m pytest -q \
  apps/api/tests/test_ibkr_connector.py \
  apps/api/tests/test_broker_admissions.py \
  apps/api/tests/test_broker_api.py
bash scripts/tests/test_compose_config.sh
```

发布记录应包含 Gateway 版本、IBKR 用户类型（paper/live，不记录用户名）、账户掩码、连接 ID、token 轮换时间、快照覆盖、最近 20 个正式交易日证据、故障演练结果和准入版本。
