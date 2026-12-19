# 项目协作指令

## 语言规范

- 面向开发者和用户的内容默认使用中文，包括 commit message、PR 描述、代码注释、文档、日志消息、错误提示、界面文案、测试描述、脚本输出说明等。
- 必要的技术标识保持英文，包括 key、变量名、函数名、类名、文件名、目录名、枚举值、状态值、API 字段、环境变量、命令参数、数据库字段等。
- 遵循主流项目风格：代码结构、命名方式和格式化规则优先与仓库现有约定保持一致，不为中文化而破坏生态工具、框架或协议的常规写法。
- 新增用户可见文案时，应使用自然、清晰、专业的中文；避免中英文混杂，除非英文是产品、协议、库、命令或字段的正式名称。
- 新增注释时，仅在解释复杂业务逻辑、边界条件或设计取舍时使用中文注释，避免重复描述代码本身。

## 提交与协作

- commit message 使用中文描述变更意图，可保留英文 scope、ticket、模块名或约定式提交类型，例如 `feat(api): 增加持仓同步任务`。
- issue、PR、review 回复和变更说明默认使用中文；引用外部英文接口、错误码或日志时保留原文并补充中文说明。
- 如果用户在后续会话中没有另行说明，继续执行以上语言规范。

## 外部工程边界

- 策略变更遵循[策略代码与数据分工](docs/development/strategy-series.md)。决策、回测和指标计算统一放在 WealthQuant，WealthOS 负责受管输入、发布、调度、账户与审计。实盘启动不得加载回测引擎。
- 开发阶段通过 editable 路径直接依赖相邻 `wealth-quant` 工作树，使用 `infra/quant-development` 的源码装配；不以 wheel、发布清单或外部发布授权作为开发前置。按实际源码 commit、工作树内容摘要和公共契约验证调用；生产发布另按不可变制品验收。
- WealthOS 可在自身 API/Worker 进程内导入独立 `wealth-quant` Python 公共 API，但不得把 WealthQuant 部署成 HTTP 后端，也不得复制其量化算法或技术 writer。
- WealthAgent 是基于成熟 Agent framework 的独立智能体服务进程。WealthOS 只通过版本化 HTTP/队列协议调用，禁止导入 `wealth_agent` 内部模块、源码路径或进程私有类型。
- WealthOS 唯一拥有 AIRequest、AICandidate、HumanDisposition、用户权限、预算/隐私政策、Task/ProgramRun 和业务审计；Agent 结果必须校验后成为候选，并始终经过人工处置。

## 策略代码分工

- 新增策略或调整边界遵循[策略代码与数据分工](docs/development/strategy-series.md)。规则、特征、决策与历史撮合在 WealthQuant 同系列包维护。WealthOS 的 `infrastructure/wealth_quant/series` 负责受管截面，`services/strategy_runtime` 负责发布、账户及运行。旧平铺入口仅兼容既有调用。

## 策略命名

- 新增、派生、改名和上下架均遵循[策略命名规范](docs/development/strategy-naming.md)。内部身份由 WealthQuant 维护，正式名称与上架权限由 WealthOS 分别登记。变更后运行 `make strategy-catalog` 和 `make strategy-check`。

## 外部数据治理

- 策略研究与优化只使用历史数据回测，可按时间顺序划分训练、验证和测试区间。不要设置未来观察日、启动持续模拟账户或把未来核验作为验收条件。

- 外部行情、网站公开数据、第三方提供的文件、券商报表和外部研究事实统一登记数据源与标准数据契约，经对应准入入口验证后才能进入业务。新增来源、字段或用途时，同时落实固定绑定、类型与单位、时间语义、权限和可追溯记录，并验证禁用、越权和失败场景。
- Web、策略、任务及 API 业务层不直接抓取网站、调用数据 SDK 或从私人缓存取得外部事实。公开观察读取受管数据入口，固定回测和验证读取受管数据版本，已登记的外部文件按原始来源和指纹复核。项目内生成的业务事实和派生结果保留输入或账本依据。
- 具体接入与验收见[外部数据治理](docs/development/os01-data-foundation.md#外部数据治理)。

## 策略系列与工程分工

- 实现或调整策略时遵循[系列开发规范](docs/development/strategy-series.md)。量化算法、费用、模拟成交与回测由相邻 WealthQuant 的同一系列维护。WealthOS 维护数据准入、运行装配、发布、账户和审计。保持纯计算、历史任务和实盘日结独立。
- 新增已登记系列使用成对的 `strategy_runtime/<系列>/research.py` 和 `production.py`。变体登记直接上级，沿用系列实现。执行 `make strategy-check` 验证边界及版本，目录变更在有完整本机研究资料时执行 `make strategy-catalog`。
- 系列数据适配放入 `app/infrastructure/wealth_quant/series/<系列>/`。历史平铺模块只兼容旧引用。登记、退役和上架分别维护，按完整编号核对 `strategy_release.PUBLISHED_CODES`，禁止根据系列或父版本自动放行子版。

## 多因子策略研究与准入

- 后续多因子研究执行[历史研究与准入标准](../wealth-quant/var/archive/strategy-series/wealth-os-20261219/docs/development/multifactor-admission.md)。实验前冻结候选、受管数据版本、切分、时序、成本和门槛，记录全部试验与失败。禁止按结果更换基准、剔除弱年份、挑选轮换起点或放宽门槛。
- 每轮完整复核保留七组基准，以跨路径、跨时期的选股和持仓增量为首要条件，执行 `../wealth-quant/var/archive/strategy-series/wealth-os-20261219/scripts/mf_generalization.py` 独立复算，并分别核验过拟合、时点可得性、路径依赖、稳健性和成交执行证据。探索结果和证据不全的版本均不得标记为实盘就绪。历史验收不授予交易权限。

## 小市值低换手 6/8 策略准入

- 后续研究执行[小市值 6/8 历史准入标准](../wealth-quant/var/archive/strategy-series/wealth-os-20261219/docs/development/small-lowto-admission.md)。固定保留 C3、BAL、BAL2 和 BAL 12% 及失败记录，先冻结再试验。第十二轮使用 `../wealth-quant/var/archive/strategy-series/wealth-os-20261219/scripts/small_lowto_audit.py` 独立复核，新增版本逐项提供同等及完整准入证据。过拟合、未来信息、路径与时点依赖、压力稳健性、实际执行任一失败或证据不全，均禁止标注实盘就绪。历史复核不授予交易权限。

## 主线趋势策略历史复核

- 后续主线研究遵循[主线趋势历史复核标准](../wealth-quant/var/archive/strategy-series/wealth-os-20261219/docs/development/mainline-admission.md)。保留六个主线基准及其历史失败记录，先冻结再回测。未经完整证据核验，禁止标注实盘就绪。历史复核不授予交易权限。

## 前端组件规范

- 前端新增、重构或评审 UI 前，必须完整阅读并遵循 `docs/development/frontend-ui.md`；该文件是界面文案、组件选择、目录边界、表单、样式、可访问性和投资工作流交互的唯一权威规范。
- 规范要求默认复用 shadcn/ui 与 `apps/web/src/components/ui`，缺少通用能力时通过官方 CLI 引入；具体组件清单和检查命令不在本文件重复维护。
- 所有页面与共享界面均须遵循[界面文案](docs/development/frontend-ui.md#界面文案)要求。优先用布局和控件表达，在相关位置保留理解用途、完成操作和判断结果所需的说明。

## 前端图形化测试

- 按 [前端图形化测试](docs/development/testing.md#前端图形化测试) 执行。优先通过 Use Computer 或 Chrome 插件操作桌面 Chrome。遇到锁屏或桌面工具不可用时，直接切换到无需解锁的真实浏览器方式继续验收。

## 开发容器热更新

- development 的 Web 和 API 必须直接监听宿主机挂载的源码。修改前端或 API 代码后，应在原容器内自动生效。调整开发命令或挂载时，按 [本地开发](docs/development/local-development.md#热更新) 验证。
