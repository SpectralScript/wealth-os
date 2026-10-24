# OS-P02-S01 来源与能力目录

类型：本轮实现与验收记录
日期：2026-10-24
范围：开发源码环境中的来源能力发现、平台配置和权限展示
状态：开发范围完成；自动化、真实 HTTP/Worker 和 Chrome 双视口验收通过
机器记录：[来源目录证据](wealth-os-source-capability-catalog-evidence.json)

## 开工身份与前置证据

本轮保留 `feat/wealth-quant-integration` 分支及开工时的 104 项未提交文件，HEAD 为
`4090cd04ba07241b9bd52bcbed1920970d826f40`。S10 证据及其绑定文件在开工时核验；
前置 JSON SHA-256 为 `1c2e452ac10af8e5abb37190064ab26dceaae2f1d8cd6282b39417b3347475c4`。
S10 原始证据和截图不覆写；本轮代码与主动维护文档另行绑定。

| 输入 | 本轮实际值 |
| --- | --- |
| 开发依赖 | 相邻 `../wealth-quant` editable 源码；未切换或发布 wheel |
| 源码 commit / 工作树 | `ca38162e57ecd9d10bb69493542a149aa9c37198`；dirty，2346 个内容文件 |
| 源码 SHA-256 | `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de` |
| 公共事实契约 SHA-256 | `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306` |
| 开发依赖锁 SHA-256 | `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868` |
| 源码执行环境 | `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4` |
| 保留 a6 wheel SHA-256 | `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 相邻 0.2.0 wheel SHA-256 | `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |

版本号不能替代工作树内容身份。wheel 仅核对保留制品，发布清单不作为源码开发前置；
源码、锁、当前 Gateway 与运行时输入仍按 S10 机制进入执行 profile。

## 唯一调用链和职责

`GET /api/v1/data/source-connectors` 和
`GET /api/v1/data/source-connectors/{code}/revisions/1/apis`
复用既有 `SourceControlService → QuantGateway.describe_sources() → WealthQuantGateway`。
这是有界的短元数据查询，不登记 ProgramRun，不新增队列、Worker 或数据库迁移。

| 公共入口 | WealthQuant 提供 | WealthOS 映射 |
| --- | --- | --- |
| `TushareConfig().create_provider().capabilities.resources/native_endpoints` | 当前默认 provider 支持的数据类型、修订语义和原始只读接口 | 来源分组、条数、检索和不可用提示 |
| `wealth_quant.data.processing.catalog.STANDARD_SPECS` | 标准 Arrow schema、spec hash 和已声明字段单位 | 字段/类型/可空/单位表格；核对 provider 的 spec hash |
| `wealth_quant.providers.optional_dependency_status` | SDK 是否安装 | 依赖状态；版本只读发行元数据，不导入 SDK 执行采集 |
| `wealth_quant.providers.akshare.provider.SUPPORTED_ENDPOINTS` | AKShare 公共补充接口集合 | 原始只读接口目录；没有公开 schema 时保留未知 |

Gateway 在读取前后验证源码身份，拒绝 TuShare schema 不一致或目录超过 256 个标准类型、原始接口或单类型字段；
AKShare 直接读取该固定源码声明的 3 项接口集合。
目录查询不打开 Workspace、不创建运行目录、不解析凭证、不调用 provider 的 fetch 或 probe。
平台仍只拥有配置、凭证引用、启停、权限、健康观察和审计；不保存来源 payload、技术分区或数据版本事实。

当前消费机器清单为 **30 个端口、48 处命名调用、4 条旧派发**；新增准入的是
`describe_sources`/`data.sources.catalog`，合计 6 个准入端口，其余 24 个旧端口继续拒绝。
未添加 `data.source.tushare/akshare` 执行能力，M6.18A/B 的未准入来源执行断言保留。
旧 wheel 静态兼容测试只投影其原有导入，同时单独断言新增源码入口拒绝 a6。

## 实际目录和页面行为

| 来源 | SDK | 当前公共目录 | 语义限制 |
| --- | --- | --- | --- |
| TuShare | 已安装，1.4.29 | 35 类标准数据、116 个原始只读接口 | 默认公开配置的能力，不证明账号积分/权限或在线连接 |
| AKShare | 未安装 | 3 个补充原始只读接口 | 缺 SDK 仍可浏览库元数据；未声明标准字段结构和单位 |

`/data/sources` 复用现有 shadcn/ui 的 Alert、Dialog、Input 和 Table，提供“查看能力与字段”。
可搜索标准定义与原始接口，展示 spec hash、history_mode、字段类型、可空和单位。
例如 `fund_prices.close` 为库声明的 `CNY/unit`；`daily_prices.volume` 未声明单位，页面保持“未声明”。
既有 27 项平台产品标准目录与这里的 35 类库标准定义分别保留，不伪造引用或数据已准备标签。

公开 DTO 把依赖、配置状态、执行准入、健康观察分开，组合原因包括：
`dependency_missing / not_configured / disabled / source_failed / not_integrated / available`。
既有失败健康观察可以展示，但不由目录查询生成新的健康结论。
启停与健康动作完成后同时刷新来源和能力投影，防止旧提示与新授权状态相互矛盾。

管理员可保存受控配置；保存不联网，也不自动启用。operator/admin 的启停受既有权限与 CAS 控制，
viewer 只读目录与配置投影，不显示配置、测试、启停动作，直接写 API 返回 403。
本轮所有真实来源的 `probe_supported=false`，界面不显示在线测试动作；即使直接请求，服务也在解析凭证前拒绝。
既有来源健康 Worker 复用该服务，未准入时不调用旧 `probe_source`，不新增来源执行实现。
库不可用时仍可读取保存的控制事实并撤销启用授权。

## 验证与证据

原始记录位于 [evidence/os-p02-s01-source-catalog](evidence/os-p02-s01-source-catalog/README.md)：

- 后端真实源码契约：公共 provider/schema 等价、声明与未知单位、无凭证/采集/目录副作用、缺 SDK、越界/schema 错配、稳定错误与权限、Worker 失败关闭。
- 前端组件：目录、权限、未接通动作、字段单位、配置、启停投影同步；OpenAPI/生成类型、Ruff、mypy、lint、typecheck、构建和 policy 另留原始记录。
- 独立 PostgreSQL/Redis/API/现有 Worker 与 Beat：真实 HTTP 401/403/503，最终 profile 的两资产风险提交、受限容器执行、保存与原引用读取回归。
- Use Computer 经真实 Chrome：1440×900 与 390×844，实际 API 元数据、搜索/无匹配、字段/未知单位、配置保存与启停、只读权限、真实失效源码环境及重试恢复。未注入浏览器响应或模拟数据。

桌面元数据、字段/单位、搜索空态、真实配置启停和来源目录 503 经原生 Chrome 验证；
Mac 锁定后通过项目允许的 Chrome 插件完成真实重试恢复、viewer、390×844 与最终焦点检查。
移动详情可独立键盘滚动，Escape 关闭后回到“查看能力与字段”；正常控制台 0 错误、0 警告。
插件输入只操作真实页面，未绕过系统锁定；逐项记录见 `browser-cases.json`。

本轮 QA 独立端口、数据库和带标签容器在验收后清理；不操作现有开发或生产库。
未采集真实在线行情、未验证来源账号权限、未准备 DataVersion、未验收 Linux amd64 或远端 CI。
既有 npm audit 过期豁免继续按首次非开发发布门禁处理，本轮没有调整依赖或放宽政策。

## 外部契约与后续宿主工作

| 编号 / owner | 精确输入与所需输出 | 阻断范围与最小验收 |
| --- | --- | --- |
| P02-G01 / WealthQuant | `daily_prices` 等标准 schema 的数值字段；需在公共 schema/元数据中声明单位及适用口径 | 不阻断 S02 显式未知的浏览；阻断受影响字段的单位换算、经济语义标签及 S06 对应真实样本验收。以固定字段的直接/平台映射一致为最小样本 |
| P02-G02 / WealthQuant | AKShare 三项原始接口；需公开可消费的响应字段、单位/未知语义与错误契约 | 若 S03/S06 选 AKShare 准备或解释原始字段则阻断；不阻断 TuShare 主线。交付一项有界原始响应及 schema/错误黄金样本；OS 不猜测响应格式 |
| P02-H01 / WealthOS | 已有公共 provider/有界只读 probe、平台配置与预算；需适配新请求、受控凭证、超时、脱敏和 Worker 调用 | S03 接入对应来源执行时验收；不是库缺少采集算法。未经准入保持当前 503，不能恢复 a6 `probe_source` |
| P02-H02 / WealthOS | 当前 DataVersion、公开 describe/query 和受控存储；需授权、固定版本、分页与容量限制 | S02 的主体工作；旧 Snapshot/canonical 端口不能仅改名后放行。公开读取不足时按固定样本登记 WQ 契约缺口 |

## OS-P02-S02 精确输入

本轮出口已完成，下一可开始 OS-P02-S02；下列输入不代表数据版本读取已经准入。

1. 核对本轮机器证据、S10 前置证据、当前源码/锁与消费清单，保留未提交变更。
2. 复用 `DataAssetsWorkspace`、现有标准目录与 API 客户端，核对实际
   `WorkspaceData.catalog_versions/describe/query`、`DataVersion`、查询条件与资源关闭契约。
3. 先用库公共 writer 生成独立固定小样本，冻结版本身份、证券/时间/known_at、修订模式、来源与字段。
   此步骤是测试 fixture，不提供浏览器任意路径，也不提前开放真实来源采集。
4. 唯一 Gateway 新适配明确版本的列表、详情与有界读取，OS 提供授权、cursor/limit、范围和响应预算，
   不复制数据 writer/技术索引，不恢复旧 ID 语义。未知单位不推断，缺失与零值分开。
5. 验收直接/平台 identity 和数值一致、空数据、缺失/失效版本、损坏/超范围与越权、关闭资源及 Chrome 分页/错误恢复。
   目录展示、配置启用和固定版本可读必须继续分别表达；数据准备任务仍归 S03。
