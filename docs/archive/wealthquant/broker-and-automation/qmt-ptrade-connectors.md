# QMT（miniQMT）与 PTrade 真实交易接入边界

类型：运维边界
状态：只读 agent 控制面已建立，原生 SDK 接入未完成
最后核验：2026-07-23
权威范围：真实交易供应商白名单、接入约束、上线前置条件和非支持范围

## 支持范围

WealthQuant 的真实交易供应商白名单仅包含：

- QMT（miniQMT）；
- PTrade。

IBKR、富途 OpenD、其它海外 Broker Gateway、其它国内券商 SDK 以及任何未列入上述白名单的连接，都不属于真实交易支持范围。不得为非白名单供应商创建 production 准入、注入交易凭证、启动真实写入 adapter，或把历史/实验代码作为可运行手册使用。

白名单表示允许建设和验收的目标边界，不表示当前已经开放实盘。当前真实交易总开关必须保持关闭；QMT（miniQMT）和 PTrade 均需完成下述接入与验收后，才能按账户单独评审。

## 统一接入模型

QMT（miniQMT）和 PTrade 都通过独立 connector agent 接入，核心 API、Web、Research Worker 不直接加载 Windows 券商 SDK。connector 必须：

- 只接受固定、版本化的内部协议，不暴露供应商原始对象；
- 按 connection ID 隔离 endpoint、token、账户白名单和回调密钥；
- 将现金、持仓、订单、成交和费用归一为内部 schema；
- 使用稳定 client order ID，查询后重试，不把网络超时当成未提交；
- 对订单、成交和账户快照进行幂等验签回传；
- 不持有数据库、JWT、研究环境变量或超出目标账户的权限；
- 网络、SDK、schema、账户身份或覆盖范围不确定时失败关闭。

供应商差异只允许存在于 connector 内部。组合、风控、审批、订单状态机、预占、对账、审计、紧急停止和准入逻辑必须复用统一领域契约。

## 当前可运行边界

仓库已提供两个独立 ASGI 入口：

- QMT：`app.connectors.qmt_agent:app`；
- PTrade：`app.connectors.ptrade_agent:app`。

两者复用固定的 `GET /health` 与 `GET /v1/accounts/{external_account_id}/snapshot` 协议。控制面已经实现：

- 至少 32 字符的独立 Bearer token；
- 非空外部账户白名单和 SDK 可见账户交叉验证；
- SDK 已加载、已登录、供应商身份和现金/持仓/订单/成交覆盖证据校验；
- 快照账户身份、时区及覆盖声明一致性校验；
- 禁止向 agent 注入数据库、PostgreSQL、Redis、JWT、Celery、Research、制品存储、凭证主密钥或核心回调密钥；
- `/health` 只返回账户数量，不暴露外部账户 ID。

Windows 主机只允许注入对应供应商的两项最小配置：

```powershell
$env:QMT_CONNECTOR_INTERNAL_TOKEN="<至少 32 字符的独立随机 token>"
$env:QMT_CONNECTOR_ALLOWED_ACCOUNTS="<逗号分隔的 QMT 外部账户 ID>"
uvicorn app.connectors.qmt_agent:app --host 127.0.0.1 --port 9011
```

PTrade 使用 `PTRADE_CONNECTOR_INTERNAL_TOKEN`、`PTRADE_CONNECTOR_ALLOWED_ACCOUNTS` 和 `app.connectors.ptrade_agent:app`。监听地址、TLS 终止和主机防火墙必须按目标网络设计收敛，不能照抄示例开放公网。

当前两个入口使用失败关闭的 SDK provider：未安装、未登录并用券商真实账户样本验收原生 bridge 时，`/health` 返回 503，快照返回 502。因此这一切片只完成了 agent 安全控制面和核心主动补拉协议闭环，不表示已具备 QMT/PTrade 原生账户同步，更不表示支持订单写入。

## 原生 bridge 输入清单

不同券商交付的客户端、SDK 版本、账户类型和字段可用性可能不同。进入原生实现前，每家目标连接必须提供并冻结：

- 券商名称、Windows 版本、QMT/miniQMT 或 PTrade 客户端版本、Python 与 SDK 精确版本；
- 账户类型、市场范围、账户 ID 取得方式，以及 SDK 登录/订阅成功和失败的权威判据；
- 资产、持仓、当日委托、当日成交的脱敏真实对象或官方导出，至少覆盖正常、空列表、撤单、拒单、部分成交、全成和查询失败；
- 每个字段的官方含义、单位、币种、时区、数量/价格精度、订单状态枚举、委托号与成交号唯一性范围；
- 手续费、印花税、过户费等费用何时可见、是否会盘后修订，以及成交查询的完整时间窗口；
- SDK 对断线重连、重复回调、乱序回调、同步调用超时和“请求已送达但响应丢失”的正式语义。

脱敏样本仍需保留对象类型、字段名、枚举值、精度和时间格式，不得用手工构造的理想 JSON 替代。上述材料缺失时只能实现 provider 接口桩，不能把公开示例或其它券商版本的字段映射写入 production bridge。

## 上线准入

每个 QMT（miniQMT）或 PTrade 连接至少完成：

1. 固定 Windows 主机、券商客户端版本、账户白名单和最小权限；
2. 现金、持仓、订单、成交和费用只读同步；
3. 正常、超时、断线、重复回报、乱序回报和响应丢失演练；
4. 至少 20 个正式交易日的完整影子运行，所有重大差异已解释并关闭；
5. 账户、策略、标的、市场、单笔/单日金额、交易时段和有效期受限的 L2 准入；
6. kill switch、凭证轮换、主机重启、恢复和人工降级演练；
7. 独立发布评审通过后，才允许在目标账户启用真实提交。

任一条件缺失时只能生成建议、订单草稿或手工下单文件，不得调用真实写入接口。环境变量或全局开关不能替代上述准入。

production 的账户绑定、L2 准入和订单提交安全检查会分别拒绝 `qmt`、`ptrade` 以外的 broker type。该白名单检查不能替代原生 SDK、影子运行和现场准入，但可阻止遗留连接因误配置重新进入真实写入路径。

## 遗留能力处置

仓库现存的 IBKR connector、IBKR 换汇 adapter 或相关配置属于遗留实验实现，不再进入发布验收、生产部署或后续功能扩展；在代码清理完成前也必须保持禁用。IBKR Flex、富途 OpenD 等受审文件导入若继续保留，只用于迁移前历史账单或公司行动事实核销，不能创建实时连接、同步当前账户、提交订单或证明真实交易支持。

当前实现成熟度见[当前状态](../../../project/status.md)，建设顺序见[路线图](../project-history/roadmap.md)，通用凭证规则见[券商凭证运行手册](broker-credentials.md)。
