# 变更记录

类型：项目历史
状态：追加维护
最后核验：2026-08-10
权威范围：已完成的重要阶段、验证基线和文档决策

本文记录可复用的阶段事实，不替代 Git 提交历史，也不维护未来计划。详细代码变化以 Git 为准，当前能力以[当前状态](../../../project/status.md)为准。较早条目记录当时事实；能力后续退役时，以时间更晚的边界决策为准，不得把旧条目当作当前运维手册。

## 2026-08-10：WealthOS 工程骨架收口

- 将完整环境编排、验证和部署实现迁入 `scripts/wealth-os`，Makefile、CI、发布 workflow
  与当前运维文档统一使用 WealthOS 主入口；`scripts/wealth-quant` 降为带迁移提示的兼容包装器。
- 新环境的 Compose project 与镜像默认采用 `wealth-os` 命名；原地升级环境若尚未配置
  `WEALTH_OS_COMPOSE_PROJECT_PREFIX`，继续使用 `wealth-quant` 命名空间，避免既有命名卷
  因机械改名而脱离。
- 保留 `wealth_quant` 数据库/用户、制品路径、研究协议标识和 `wealth_quant_data` SDK，明确
  WealthQuant 是 WealthOS 内部量化模块与历史数据兼容边界，不进行无迁移方案的破坏性重命名。
- 生产环境 secret 在迁移期兼容 `WEALTH_QUANT_PRODUCTION_ENV`，新配置统一为
  `WEALTH_OS_PRODUCTION_ENV`；旧 secret 只有在目标环境完成切换验证后才能删除。

## 2026-08-09：WealthQuant 升格为 WealthOS 第一阶段

- 以 WealthAtlas `WA-ARCH-20260809-04 / WA-OPS-20260809-11` 为正式基线，确立 WealthOS 核心数字运行平台身份；WealthQuant 保留为量化能力模块，不进行破坏性重写。
- 新增通用 WorkflowRun、WorkflowTask、WorkflowApproval 和追加式 WorkflowAuditEvent，正式目录覆盖 `WA-WF-01..11`，并建立来源版本、人工确认、结果写入/回读和完成门禁。
- Web 导航收敛为“今日、工作流、市场、研究、证券、量化、组合、风险、决策与复盘、学习、系统”十一个一级入口；新增工作流运行中心和学习入口，今日工作台增加运行摘要。
- 新增 `scripts/wealth-os` 统一入口并保留原脚本作为内部兼容实现；API、包元数据、页面标题和开发文档统一为 WealthOS。
- 后端全量 pytest、前端 305 项 Vitest、目标 Ruff 与 strict mypy、ESLint、TypeScript、Next.js production build、空库 Alembic `upgrade head` 和 Chrome 图形化主路径均通过；Chrome 实际创建并启动 `WA-WF-11`，今日工作台正确回读唯一下一步，控制台无 warning/error。

## 2026-08-01：标准数据目录采用统一三级分类

- 参考 AKShare 按数据对象和市场划分目录、TuShare 按基础数据、行情数据、财务数据等用途划分目录的方式，平台固定采用“数据对象 → 市场或范围 → 数据主题”三级分类。
- 一级菜单统一为股票、指数、基金、宏观经济和利率；实时行情归回对应对象的行情数据，A 股行业归属归入股票行业分类，不再单列“实时数据”或笼统的“中国市场”。
- 前端分类默认展开，显示每级数据项数量和当前筛选路径；新增紧凑的“分类说明”浮层，并在数据详情展示完整分类路径。
- 后端 26 项标准数据测试、前端 6 项交互测试、Ruff、ESLint、TypeScript 和 Chrome 实际页面验证通过。

## 2026-08-01：标准数据字段类型与查询控件统一

- 标准数据字段契约新增格式、示例、正则约束、枚举可选值和允许的筛选操作；日期统一为 `YYYY-MM-DD`，日期时间统一为包含时区的 RFC 3339，交易所、上市状态、财报类型、公司行动类型、基金市场和利率期限等使用明确枚举。
- 按需读取接口新增 typed `filters`，内部应用服务、FastAPI、缓存读取和 `wealth_quant_data` SDK 共用字段级校验与筛选语义；类型不符、枚举越界、格式错误或不支持的操作会返回可定位到字段的错误。
- “查询与接入”根据字段类型生成枚举单选/多选、布尔选择、日期和日期时间范围、数值范围或文本包含控件；对象字段的固定范围同样改为多选，调用示例实时反映当前条件。
- “数据详情”补充输入类型、时间格式、标准字段格式、枚举范围和示例；后端标准数据测试、SDK 测试及前端交互测试覆盖类型约束和请求透传。

## 2026-08-01：统一全系统错误响应与外部数据源排障详情

- 主 API、券商连接服务和沙箱网关统一返回包含错误码、标题、原因、分类、排查建议、可重试性、诊断信息和请求 ID 的错误信封，并保留 `detail` 兼容旧调用方。
- 外部数据源的即时连接测试和定期健康检查现在返回同一错误详情；AKShare、TuShare 等失败原因由后端公共错误目录生成，前端不再重复维护错误码文案。
- 标准数据、外部数据源和通用请求失败共用同一前端错误组件，统一展示排查建议、请求 ID 和按需展开的技术详情，并只在错误允许时提供重试。
- 原始异常进入响应前统一脱敏 Token、密码、Cookie、Authorization 和凭证字段；未处理异常不向客户端暴露原始内容，可通过请求 ID 在服务日志中关联排查。

## 2026-08-01：标准数据采用外部主流对象代码

- 股票、ETF 和基金标准数据统一使用带市场后缀的 `ts_code`，指数使用 `index_code`，交易所使用 `SSE`、`SZSE`、`BSE`；标准数据接口不再返回哈希形式的 `instrument_id`、`action_id` 等内部自定义对象 ID。
- 股票行情、估值、复权、财务、公司行动、指数成分和行业归属的字段契约、主键与转换器同步迁移；公司行动改用证券代码、报告期、事件类型、公告日和知识时间组成可解释主键。
- 按需读取会把裸代码、`sh/sz/bj` 前缀和交易所别名规范为外部常用格式，再用于来源包参数和数据库缓存键；新转换器版本不会读取旧字段契约缓存。
- 标准数据详情、查询表单和调用示例统一使用“证券代码”“基金代码”“指数代码”“交易所代码”等准确术语，不再把外部代码笼统称为平台内标识。

## 2026-08-01：标准数据通用更新与缓存过期策略

- 标准数据更新统一收敛为按需缓存、实时直取和少量计划更新三类方式；15 项落库数据默认在调用时按对象和范围检查缓存，3 项实时数据继续每次直取且不落库。
- 缓存过期从单一固定 TTL 扩展为固定时长、每日截止、每周截止和每月截止四类通用策略，由服务端统一按时区、有效工作日和日历边界计算 `fresh_until`。
- 日行情、估值、基金行情和利率按工作日收盘后的截止点失效；财务公告和公司行动按自然日截止；指数成分按周、行业分类和交易日历按月；证券资料和宏观指标按固定时长，避免周末或非发布窗口重复调用外部 API。
- “更新数据”模态框在当前规则旁提供轻量弹出说明，默认不占主内容区域；桌面和 `390×844` 窄屏均无内容溢出，清空历史消息并刷新后 Chrome 控制台无应用错误。
- 新鲜度策略随 version 8 数据契约发布，避免修改已冻结契约；数据平台相关后端回归、目标 Ruff 与 strict mypy、Web 309 项 Vitest、ESLint、TypeScript、production build、OpenAPI 同步和 `git diff --check` 通过。

## 2026-08-01：统一标准数据模态框样式

- 新增标准数据专用模态框骨架，统一“标准数据”标识、标题说明区、内容留白、关闭入口、内部滚动和窄屏边距；按内容密度提供紧凑、常规、宽型三档尺寸。
- 数据详情、更新数据、运行记录、数据质量、数据版本、查询与接入，以及手动更新、运行详情、质量问题、快照和接入示例等二级弹层全部复用同一骨架，原有业务状态和按需请求逻辑保持不变。
- 弹层内容区统一为灰色滚动背景上的单层白色卡片；“数据详情”等普通内容由共享骨架提供卡片，已有根级 Card 的管理面板直接复用自身卡片，避免重复外框。
- 新增三档尺寸和单层内容卡片组件测试；Web 307 项 Vitest、ESLint、TypeScript 和 production build 通过。Chrome 在 1280×720 桌面视口与 390×844 移动视口验证弹层无横向溢出、长内容可在弹层内滚动，控制台无应用错误或警告。

## 2026-08-01：移除旧标准数据兼容实现

- 删除早期单独维护的 A 股证券名录、交易日历、日行情定义和对账实现；15 项落库标准数据统一由标准数据目录生成 version 4 的 DataAsset、DataContract、MaterializationDefinition 与质量政策。
- 删除与统一目录重复的 G6 复权因子、公司行动、财务事实和利率定义，只保留交易状态、汇率、GICS、ETF 持仓、市场文档和派生特征等非重复支撑资产。
- 删除旧证券名录连接器、市场日历连接器、旧原始数据提取/提交/转换执行方法以及历史 RawObject 回读分支；新运行只在当前任务内暂存外部响应，并直接生成标准数据分区。
- 删除旧定义、旧冻结基线、旧里程碑和兼容组合入口对应的测试与 fixture；切换、来源选择、消费者和生产注册表测试全部改为验证统一标准数据目录。

## 2026-08-01：标准数据目录运行定义完整落地

- 为目录中全部 15 项落库型标准数据建立可编译、可重复部署的 DataAsset、活动字段契约、包原生物化规则、质量检查和质量政策；3 项实时数据继续按请求直取且不创建落库定义。
- 现有 7 项早期资产保留永久身份和历史版本，并发布与当前标准目录一致的新版契约；此前缺失的每日估值、财务指标、指数行情、指数成分、行业归属、基金资料、基金日行情和宏观指标补齐首版运行定义。
- Data Worker 根据标准数据项固定的来源直接打开 AKShare 模块或 TuShare Pro 客户端，调用目录声明的原始 API，在内存中转换后只提交标准数据；外部响应正文不进入数据库或对象存储。
- 证券相关标准数据显式依赖“A 股证券基本信息”的已发布快照，将来源代码转换为稳定 `instrument_id`；所有资产统一执行非空、必填字段和主键唯一性检查。
- 新增完整目录幂等部署入口；API 读取标准数据目录或创建运行前会确保定义和质量政策已激活，并在存在已配置主来源时建立活动来源政策。G8 控制面切换同步升级为 21 项完整资产目录。
- 开发环境的数据 Worker 新增本地不可变对象后端，与 S3 共用同一提交端口；修复 PostgreSQL outbox JSON 比较、Release/ReleaseHead 写入顺序、宏观累计季度解析和目录抽象数值类型与 Arrow 物理类型不一致的问题。
- development 真实运行 `cn_macro_indicators` 已完整通过分区规划、AKShare 原生包拉取、转换、Parquet 提交、质量检查、快照组装、research 发布和 watermark 推进；TuShare 套餐限频也会返回明确的“超过当前套餐限额”错误，不再只显示 `Exception`。
- 标准数据、目录部署、生产运行时、运行创建、任务执行、快照发布和数据切换定向 pytest，以及相关 Python 文件 Ruff 检查通过。

## 2026-08-01：标准数据管理能力按运行事实开放

- 新增标准数据能力查询接口，按保存模式、活动字段契约、物化定义和质量检查定义返回当前真正可用的功能；尚未部署运行定义的落库数据只保留“数据详情”，不再展示点击后才发现不可用的更新、记录、质量、版本和查询入口。
- 实时数据保留“数据详情”和“查询与接入”，并在模态框内真正调用固定来源与转换器，展示来源配置、原始 API、获取时间、返回规模和标准字段预览；失败沿用数据平台结构化错误，便于直接排查配置或上游连接。
- “拉取设置”收敛为“更新数据”：更新频率和过期补拉规则来自标准数据定义，不允许用户为单个数据项另建一套任意计划；已部署的系统计划仍可查看和手动触发，也可按时间范围立即更新。
- “版本发布”收敛为“数据版本”：标准数据流水线负责生成不可变快照和发布记录，页面只查看版本证据；质量问题的解决、重新打开和有期豁免均在当前数据项模态框内完成，不再跳转到旧的大页面。
- 已落库数据预览改用标准数据专属查询接口，Python 示例改用 `client.standard_data.query(...)`；实时示例使用 `client.standard_data.live(...)`，前端演示与 SDK 的实际调用路径一致。
- API Ruff、定向 strict mypy、标准数据模块 9 项 pytest，以及 Web 全量 ESLint、TypeScript、303 项 Vitest、production build 和 UI 结构扫描通过。
- Chrome 验证未部署落库数据只显示数据详情；实时行情可以发起真实请求，当前 development 环境在没有可用来源时于原模态框展示 `source_unavailable` 和外部数据源排查路径，弹层宽度、滚动、表单和代码示例无溢出。

## 2026-07-31：标准数据项模态框式管理

- 数据侧边栏收敛为“外部数据源”和“标准数据”两个入口；标准数据拉取、运行记录、数据质量、版本发布、查询与接入不再作为并列页面入口，而是固定到每个标准数据项详情中。
- 标准数据目录右侧仅保留当前数据项的关键信息和操作入口；落库数据项提供“数据详情、拉取设置、运行记录、数据质量、版本发布、查询与接入”六个按钮，实时数据项只显示适用的详情与接入入口。
- 六类功能分别使用独立宽模态框，按需加载当前功能的数据；字段契约与固定来源、手动和计划拉取、运行排障、质量处理、快照发布、FastAPI / Python 接入互不挤占，不再进入“查看快照、字段契约和生成记录”式长页面。
- 旧的 `/data/assets/[assetKey]` 详情入口重定向回标准数据目录，并自动选中对应数据项、打开数据详情模态框；当前环境尚未部署运行资产时仍可查看字典定义，并明确禁用不可执行动作。
- Web ESLint、TypeScript、301 项 Vitest、Next.js production build、UI 结构扫描和 `git diff --check` 通过；Chrome 验证桌面端标准数据目录、详情弹层、管理弹层和旧入口回跳均正常。

残余风险：本地 development 数据库尚未部署标准数据运行资产，因此真实 Chrome 只覆盖执行动作的禁用态；立即拉取、计划创建、运行处置和固定快照查询的成功态由组件测试覆盖，接入完整运行资产后仍需补充真实数据端到端冒烟。

## 2026-07-31：外部来源包直连与完整包原生 API 目录

- 收紧外部数据源职责为来源包装配、连接配置、凭证、健康检查和 API 能力展示；新增 `SourcePackageRegistry`，向未来的标准数据转换器直接返回 AKShare 模块或 TuShare 官方 Pro 客户端，不提供平台自定义的通用 `execute`/`fetch` 代理。
- 新增统一 `NativeSourceConnectorSpec` 与规范注册表，AKShare、TuShare 的包版本识别、原生客户端工厂、官方文档、API 目录、目录展示和兼容领域定义均由同一种声明生成；未来连接器只需在组合根注册一项规范，不再分别修改包注册表和来源目录。
- 抽取通用 `load_source_api_groups`，统一校验所有来源包目录的分组、接口唯一性、简介、参数和文档链接；AKShare、TuShare 删除各自重复的 JSON 解析实现，未来连接器沿用同一静态目录格式和通用前端浏览器。
- 明确 API 选择、请求参数、上游响应解释、字段与证券标识统一、契约预检及质量检查均由依附于具体标准数据的转换器负责；转换器将在未来标准数据项目中逐项实现，外部数据源不预先绑定标准数据。
- 删除 AKShare Transport 的任意 API 通用执行入口；当前日线 Stream 连接器只作为已发布运行和健康检测兼容，不再作为来源包能力扩展边界。
- AKShare 目录扩展为 1094 个本地可调用接口，覆盖官方数据字典全部主题并以包公开函数补齐文档缺口；TuShare 目录扩展为 355 个接口，包含 238 个 Pro 文档接口和 117 个不重复的包级函数。两者均由已安装包接口集合执行完整性校验。
- TuShare 生成器增加 `--package-only` 离线补齐模式；官方文档站临时不可用时保留已有 Pro 元数据，只更新本地包级接口，不因单个文档页面故障阻断目录维护。
- 外部数据源添加、配置和详情页面删除“单次读取数量”等标准数据请求参数；API 二级模态框不再显示数据流或标准数据绑定状态，统一标识“包原生接口”，并说明标准数据转换器直接调用和转换。

## 2026-07-31：AKShare 股票、指数与宏观完整原始 API 目录

- 按 AKShare 官方数据字典和 `akshare==1.18.81` 生成本地能力目录，完整收录股票 375 个、指数 87 个、宏观 215 个接口，共 677 个；每项保留官方分类层级、用途、输入参数和精确说明链接。
- AKShare Transport 增加按官方接口名执行任意已收录 API 的通用入口，并在调用前校验本地 SDK 版本和能力白名单；当前 SDK 未顶层导出的 `stock_zh_a_tick_tx` 通过明确兼容映射调用同源内部函数，对外名称不变。
- 连接器列表只返回 API 总数，完整目录通过独立详情接口按需加载，避免在外部数据源主列表传输 677 项元数据；目录 DTO、服务和前端均按连接器分组设计，可复用于 TuShare 及未来连接器。
- 数据源详情改为摘要和“查看原始 API 目录”入口；独立二级模态框提供可折叠多级菜单、接口总数、跨名称/用途/目录搜索、分批长列表、参数表、标准数据使用状态和官方文档跳转。桌面端使用三栏浏览，窄屏改为分区纵向滚动，技术字段不拆字。
- 新增 `scripts/generate_akshare_api_catalog.py`，从官方 Markdown 与页面锚点确定性生成本地 JSON，并清除仅用于 Markdown 展示的加粗、代码和链接标记；运行时不依赖文档站点在线。
- API 目录、连接器与数据操作 29 项定向 pytest、Ruff、Web 299 项 Vitest、ESLint、TypeScript、production build、UI 结构扫描和 `git diff --check` 通过。Chrome 完成数据源详情、二级目录、搜索、参数表和长列表视觉验收，浏览器 390×844 视口完成响应式复核，控制台无应用错误或警告。

## 2026-07-31：标准数据驱动拉取与仅标准数据存储

- 数据拉取改由目标 `DataAsset` 及其生成规则发起；新运行不再生成或提交 `RawObject`，而是在单个任务中临时读取外部响应、完成转换与质量检查，并只持久化 `CanonicalPartition`、Snapshot 和 Release。
- 标准分区仍保存外部数据源、接口、响应内容哈希、行数和连接器版本等审计摘要，但不保存外部响应正文；历史 RawObject 结构仅用于兼容既有记录，不再进入新运行链路。
- 新运行 DAG 将原先的采集、原始提交、转换和标准提交合并为“拉取并保存标准数据”，避免外部正文为跨任务传递而落盘；旧步骤被安全拒绝并提示重新创建运行。
- “自动更新”明确为“标准数据拉取”，区分实时拉取、定时拉取和周期拉取，并保留交易日历及上游标准数据发布触发；创建计划不再提供“只采集原始数据”。
- 外部数据源、标准数据、运行记录、快照和详情页面统一说明：外部响应只在转换过程中短暂使用，平台真正保存和消费的是标准数据。

## 2026-07-31：外部数据源配置与连接检测

- 移除外部数据源的全局启停语义。Source 只表示已保存的外部连接；具体标准数据通过 SourceSelectionPolicy 独立选择主来源、备用来源、交叉校验或多来源组合，不再由数据源列表决定统一使用关系。
- 数据源健康状态只由最近一次正式连接检测投影，列表提供直接检测入口；保存前的参数测试不改写正式健康事实。“添加”和“配置”均可设置 5 分钟到 7 天的定期检查间隔，Data Scheduler 每分钟扫描到期来源并交由 Data Worker 检测。
- 将“已配置的数据源”提升为页面主要工作区，列表直接提供配置、详情和删除操作；所有操作均在模态框内完成，不再依赖详情页面跳转。
- 删除页面内独立的“支持的连接器”区域；“添加数据源”模态框统一承担连接器选择、版本、可读取原始 API 和凭证要求说明。
- 连接器版本优先展示当前运行环境实际安装的 AKShare、TuShare 库版本；库不可用时改用包含日期的内置发布版本，不再展示与连接能力无关的目录修订号。
- 增加“添加数据源”入口：先在模态框内选择连接器，再完成名称、用途、更新计划、凭证和数据流配置，也可在保存前单独测试连接。
- 添加、配置与详情模态框在桌面端使用更宽的内容区域，在中小视口改为单列；长文案、连接器版本、状态、按钮和测试结果禁止被不合理压缩，并可在弹层内部滚动、换行，不再越过弹层边界。
- 新建和修改配置均提供独立的“测试连接”；“保存并测试”会先保存配置，再生成正式健康检查结果。AKShare 使用公开接口；TuShare 由用户直接填写 Token，服务端立即加密保存，页面和读取 API 均不回显完整 Token。
- 连接测试逐项展示原始 API、检查内容、响应时间和结果；失败时补充中文失败原因、针对性排查建议和可用于查询 API 日志的稳定技术代码。
- 开发环境默认装配轻量连接探针，不再因未启用完整生产数据运行时而返回“运行时尚不可用”；AKShare 可直接检测，TuShare 优先使用当前数据源加密保存的 Token，仍兼容既有 `TUSHARE_TOKEN` 或 Vault 引用。
- AKShare A 股历史行情在东方财富入口发生连接中断、代理失败或 SSL 连接失败时，会自动切换到 AKShare 的腾讯历史行情入口；限流、权限和数据结构变化仍然失败关闭，采集证据记录实际使用的 API，不把备用数据伪装成东财返回。
- 数据源详情模态框列出当前平台本地实现的全部原始 API、用途简介、本地可读取状态和官方说明入口，避免把上游连接器的完整 API 目录误认为平台已支持能力。
- 增加数据源软删除能力：删除后停用并从目录隐藏，同时保留历史运行、审计事实和数据源标识，避免破坏可追溯性。
- Web 全量 Vitest、ESLint、TypeScript、Next.js production build，以及数据源 API、AKShare、TuShare、生产探针和迁移定向测试通过；Chrome 覆盖桌面端、390×844 移动视口和配置、详情、删除模态框。

## 2026-07-31：数据模块中文文案、数据分层与导航简化

- 删除数据工作区主内容区内的重复页面导航和共享契约提示，外部数据源、标准数据、自动更新、运行记录、数据质量、版本发布、查询与接入仅由主侧边栏切换；外部数据源固定为第一个子菜单项。
- 明确区分“来源原始数据”和“平台标准数据”：前者是外部数据源直接返回并留存的不可变载荷，后者是平台完成清洗、字段与证券标识统一、口径转换和质量检查后供研究、回测、风控与交易使用的数据；现有 API 字段和领域类型保持不变。
- 重写七个列表页及对应详情页的用途说明、标题、表单标签、空态、反馈和操作提示；以“数据快照”“已发布版本”“查询回执”“下游使用影响”等常用中文表达为主，必要时仅首次保留英文术语。
- 增加状态、运行目标、触发方式、数据类型、发布渠道和环境等服务端枚举的中文展示映射；API 提交值和技术标识保持不变。
- 数据模块 UI 结构扫描无新增偏离；Web ESLint、TypeScript、74 项相关 Vitest、Next.js production build 和 `git diff --check` 通过。
- Google Chrome 覆盖七个数据主页面，并在 1492×768 桌面和 390×844 移动视口复核“标准数据”“外部数据源”及查询页；确认左侧导航唯一、数据分层说明可见、表单窄屏纵向排列且无内容溢出，清空历史消息后无新增控制台错误。空库状态下未覆盖真实长表格和详情数据密度。

## 2026-07-31：G9 执行、生产数据面、可观测性与第三次全链路验收

- `DM-61` 建立 transactional outbox publisher、五种 `RunTarget` 的幂等 TaskRun
  DAG、依赖推进、dispatcher、production task executor 和 Celery Worker。Run、
  Partition 与 Materialization 从 durable facts 汇总终态；重试复用原运行，并覆盖
  所有目标首次失败后的恢复。
- `DM-62` 为目标端口建立 S3 兼容 raw/canonical/manifest/export store、
  canonical locator 与有界缓存，加入 Vault KV v2 resolver、production
  Connector/transform/check registry、Source probe 和 query/export 组合根。
  production 不回退本地路径，secret 不进入 DTO、日志或审计。
- `DM-63` 接入 14 项低基数 Prometheus 指标、统一 JSON 执行日志、API `/metrics`、
  Worker metrics server、Grafana Data Platform Dashboard 和十类告警；配置检查与
  rules 故障注入通过。
- `DM-64` 在隔离 PostgreSQL 和真实 MinIO 上完成第三次验收。实际 HTTP 创建 Run
  经 outbox/Worker 完成；13 个资产具有正式 research Release 基线并可固定 Snapshot
  查询，API/SDK/Agent receipt 与四类消费者证据闭合。验收期间修正终局迁移的
  PostgreSQL schema 歧义和删除顺序，并将 PostgreSQL 合约测试改为每例独立数据库。
- 权威 `./scripts/wealth-quant test verify` 全部通过，包括容器内完整后端/SDK、
  Ruff、strict mypy、Web ESLint/TypeScript/Vitest/production build、CLI 与 Compose；
  另行通过 18 项 PostgreSQL 合约、真实 MinIO、Prometheus 和 headed Google Chrome
  桌面/移动端验收。开发验收账号已停用，会话已撤销，审计事实保留。

G9 结论为工程制品恢复发布准入。`DM-59` 真实 production 原子切换没有获得授权、
没有执行；必须由用户对目标环境、制品版本、维护窗口和操作范围另行明确授权。完整
证据见[数据模块最终验收报告](../data-platform-transition/data-module-final-acceptance.md)。

## 2026-07-30：G8 离线迁移、切换与强制清除发布准入

- `DM-50..DM-53` 建立只读确定性 export bundle、控制面幂等导入、RawObject/canonical/
  Snapshot/Release/lineage 重建，以及十步切换状态机。secret 只保留 vault 引用，
  旧对象逐条具有 disposition，journal 不可覆盖；故障注入可整体恢复旧制品与数据库
  备份，不让新系统回读旧表。
- `DM-54..DM-56` 将 main router、Worker、Scheduler、CLI、研究、风险、绩效、交易和
  正式前端导航装配到目标数据平台；删除旧 route/application、DataHub catalog/
  provider/adapter/job、ORM、task、CLI、DataItemRecord Python 访问、旧页面、
  feature/client/type/test 和统一兼容 client。旧 API 返回 404，不存在 fallback、
  dual-read、dual-write 或 compatibility facade。
- `DM-57` 新增不可逆 Alembic `20260730_0112`，显式解除引用并删除旧表、权限及旧
  归档/提取表。空库直升和旧 head 副本升级均得到纯目标 schema。对象清理只接受带
  SHA-256、大小、`reference_count=0` 和核验证据的精确 key，完整预检后删除，拒绝
  glob、目录和宽前缀。
- `DM-58` 在两个独立 production-equivalent 副本身份执行同一正式 runbook，步骤与
  状态一致；第二次演练清理 manifest 已冻结并校验 hash。发布运行手册明确批准角色、
  120 分钟维护窗口、40 分钟 RTO、旧写入停止后的零损失恢复点、80 分钟停止线和
  整体回滚条件。
- Dashboard 与 Trading 的目标质量事实通过独立 Repository/UoW 端口读取，业务
  Session 不直接查询数据平台 ORM；隔离 SQLite 浏览器回归确认 Dashboard 投影为
  200，跨 schema 会话边界保持闭合。

验证结果：完整 API pytest、cutover/对象清理/迁移定向测试、API Ruff、348 个应用
源文件 strict mypy、独立 SDK pytest、Web Vitest/ESLint/TypeScript/Next.js
production build、OpenAPI/route/task/bundle 负向扫描及浏览器数据工作区验收通过。
G8 结论是“可发布”；`DM-59` 真实 production 切换未授权、未执行。详细证据见
[G8 发布准入记录](../data-platform-transition/data-module-g8-acceptance.md)。

## 2026-07-30：G6 资产逐项迁入里程碑门禁

- `DM-37..38` 建立永久证券身份与市场日历/时段/规则。证券代码变更、退市和跨市场
  标识不改变 UUID；日 K 直接消费正式身份契约。交易日历覆盖半日市、休市修订、
  结算日和历史决策时钟，并驱动日 K market-calendar 自动化。
- `DM-39..43` 建立交易状态、复权因子、公司行动、三表 required-input 财务事实、
  FX 与独立利率曲线。production tradable gate、raw/qfq/hfq、零事件分区、
  entitlement、published_at 防未来泄漏、BASE/QUOTE 和 day-count 均为契约规则。
- `DM-44A..45A` 建立授权 GICS 文件、ETF 持仓和市场文档。文件 hash/license、
  整批原子性、永久成分身份、权重合计、白名单 HTTPS、内容寻址原文和正文权限均
  失败关闭。
- `DM-45B` 建立 `derived_market_features`。定义中没有 Source Stream，只接受日 K、
  复权因子、财务事实和交易状态四个冻结 Snapshot，逐产物保存上游 manifest 聚合
  hash、计算代码 hash 与参数 hash。
- 统一的 G6 资产规格骨架只消除 Definition/Policy 机械重复；各资产仍拥有独立永久
  身份、DataContract、Stream、物化、专用语义和冻结基线。完整目录包含 13 个资产、
  11 个受控 Stream 与 9 个受控 Connector，DAG 无环。
- 隔离数据库完成真实 catalog deploy/activate，逐资产核对 active contract、
  materialization、checks 和 quality policy；每个资产都生成真实 Parquet research
  Snapshot/Release 并通过 DuckDB point-in-time query。静态扫描确认新增资产与
  Connector 不导入旧 DataHub、旧 market/datahub model 或旧任务服务。

验证结果：G6 定向 47 tests 与完整 API pytest 全绿；全量 Ruff、401 个应用源文件
strict mypy、全资产 frozen baseline 和 `git diff --check` 通过。完整回归曾发现
DM28 日 K 端到端身份 fixture 未跟随正式证券身份契约，已补齐市场、交易所、币种、
证券类型、identifier type 和状态后重跑全绿。下一阶段为 `DM-46A`。

## 2026-07-30：G5 新数据工作台里程碑门禁

- `DM-32` 建立目标 OpenAPI 生成类型之上的单一 `DataPlatformClient`、稳定 query
  keys、结构化错误、Query Provider 和隔离工作区 frame；七个新入口不调用旧
  products/items API，也不导入旧 data feature、client 或 type。
- `DM-33A..33B` 完成资产与 Source 目录/详情：资产 lifecycle、catalog health 和
  contextual fitness 分开呈现；契约、物化、来源政策、Stream、健康、额度和依赖
  资产均有独立证据，凭证只写不回显，Source 角色不被全局化。
- `DM-34` 完成 AutomationPolicy 与 DataRun 页面；触发、范围、执行目标分开建模，
  Task、Partition、Attempt、取消、重跑和恢复动作全部消费服务端状态与
  `allowed_actions`，前端不维护第二套运行状态机。
- `DM-35A..35C` 完成质量问题处置、Snapshot/Release 发布与数据接入页面；waive
  收集用途、批准人、期限和原因并保留原检查证据；Snapshot 与 Release 不混用，
  production 发布必须具有实时 allowed Fitness、原因和独立危险确认；有界查询显式
  冻结 selector、scope、decision time、semantics 和 fields，并展示完整
  QueryReceipt、lineage 与无 secret 的 API/Python 示例。
- `DM-36` 使用 Google Chrome 完成 1490×768 桌面与 390×844 窄屏、键盘焦点、
  表单标签、成功/空/加载/错误/恢复、下游影响和 production 危险确认验收。成功态
  使用仅存在于页面内存的临时响应夹具，未写数据库、对象存储或实际执行发布。
  现有生产页面只暂时隔离到 `/data/products` 与 `/data/legacy/*`，没有兼容 facade
  或新旧双读，并将在 G8 直接删除。详细记录见
  [G5 图形化验收](../data-platform-transition/data-module-g5-acceptance.md)。
- 最终全量回归发现 Source 依赖资产查询已进入
  `MaterializationDefinitionRepository`，而旧的精确方法集合测试未同步登记；
  已补齐 Repository 契约断言并通过定向及完整回归。

验证结果：G5 定向 8 files/26 tests 与 Web 全量 62 files/404 tests 通过；
ESLint 零 warning、TypeScript 和 Next.js production build 通过；目标 Catalog、
Operations、Quality/Release、Access API 20 tests 通过；API Ruff、395 files
strict mypy、OpenAPI manifest/TypeScript 生成一致性通过；隔离 PostgreSQL/Redis
完整 API+SDK 套件通过（arm64 按既有约定跳过 1 项可选 Qlib 原生冒烟）；
`git diff --check` 通过。下一阶段为 `DM-37`。

## 2026-07-30：G4 日 K 隔离链路里程碑门禁

- 新增 G4 聚合验收，以真实 FastAPI 应用、`DataAccessService`、
  `RepositorySnapshotResolver` 与 DuckDB 查询内核贯通正式
  `cn_a_daily_bars` 的 API、独立 Python SDK 和受限 Agent 三种入口。三者解析到
  同一 Snapshot/Release，并具有一致的 manifest/query/result hash、scope、
  semantics、fields 与 rows 证据；独立消费事件保留各自 receipt ID、签名和时间，
  不把审计身份错误合并。
- 新增目标运行时静态隔离门禁，覆盖 route、composition、
  domain/application/infrastructure、Worker 和 SDK，拒绝旧 DataHub 模块、旧表或
  旧服务导入；路由聚合测试确认旧 products/workspace route 仍未切换，而目标
  `/api/v1/data/*` 路径使用新 handler。
- 统一验证脚本现在在隔离 test image 中同时执行 API 与 SDK 的 Ruff、strict mypy
  和 pytest，避免 SDK 只在宿主机通过。

验证结果：3 个 G4 聚合用例与 DM-27..31 组合回归通过；宿主机及隔离
PostgreSQL/Redis 完整 API+SDK 共 1383 tests 通过；API 395 files 与 SDK 7 files
strict mypy、全量 Ruff、Web ESLint/TypeScript/378 Vitest/Next.js production build、
OpenAPI 清单/TypeScript 生成、Alembic head `0111`、CLI、四环境 Compose 和
`git diff --check` 全部通过。下一阶段为 `DM-32`。

## 2026-07-30：DM-31 Python SDK 与 Agent 工具

- 建立独立 `packages/wealth_quant_data` 薄包，提供 typed selector/request、同步与异步
  `DataClient`、资产资源接口、结构化错误和 DataRun 终态轮询；SDK 只调用目标
  OpenAPI 路径，不导入服务端 application/domain/infrastructure、provider 或旧
  DataHub。
- Query/Export 结果提供常用版本字段并无损保留完整 `QueryReceipt`，包括未知的前向
  兼容证据；Arrow IPC stream/file 按服务端相同 canonical 算法校验行数与结果
  SHA-256，导出 bytes 独立核对 artifact hash。
- JSON preview 可单向投影为 Arrow、Pandas 或可选 Polars，但不会拿 JSON 推断 schema
  冒充服务端原始 Arrow hash。
- 首批 `RestrictedDataTools` 只包含资产列表/详情、contextual fitness、research
  preview、typed lineage、受确认 Run 创建和 Run 状态。preview 限制 100 行、
  16 字段和 64 MiB，lineage 固定不返回 consumer；Run 写入要求宿主注入与请求原因
  绑定的 opaque confirmation ID，并由构造时注入的 verifier 核验；缺少 verifier
  或确认未登记时失败关闭。Agent 不提供 export、发布、waive、任意 SQL、来源或
  质量写入。
- API test image 会复制 SDK 源码并执行独立测试，SDK 路径/方法由目标 OpenAPI 契约
  测试持续核对。

验证结果：11 个 SDK/Agent/OpenAPI 专属用例及目标 API、查询、血缘、运行、质量、
目录、架构和旧清单组合回归通过；完整 API+SDK 共 1380 tests 通过；API 395 files
与 SDK 7 files strict mypy、全量 Ruff、Web TypeScript、OpenAPI 清单/生成类型、
Alembic `0111`、Compose 配置、独立 wheel/sdist 构建和 `git diff --check` 通过。
下一阶段为 `G4` 日 K 隔离链路里程碑门禁。

## 2026-07-30：DM-30C 查询、导出与 lineage API

- 新增 HTTP 无关 `DataAccessService`，开放 `POST /api/v1/data/query`、
  `POST /api/v1/data/exports` 和 `GET /api/v1/data/lineage` 三个目标路径；
  route 仅映射认证、DTO 和稳定错误。
- query 使用 typed Release/Snapshot selector、显式 scope/decision time/semantics/
  fields 和硬预算；consumer identity 由认证主体派生，复用 DuckDB Snapshot/PIT
  内核并返回完整 Ed25519 QueryReceipt，不接受任意 SQL 或对象路径。
- export 必须由服务端重新查询，并核对 QueryReceipt 签名、版本、行数与结果 hash；
  Arrow/Parquet 不可变写入后只返回 opaque artifact ref、hash、大小和时效，不公开
  object/manifest URI 或本地路径。
- lineage 从已闭合 Snapshot/Run/OpenLineage/QueryReceipt 事实生成 typed
  nodes/edges，事件、回执与节点数均有上限；消费者影响面仅 operator/admin 可见。
- 旧 DataHub 同名 lineage route、查询函数和 DTO 已直接删除，不保留兼容响应。
  OpenAPI manifest 与 TypeScript 类型已同步。

验证结果：4 个 DM-30C 专属 API 用例及 Query/Fitness、Lineage/Receipt、质量发布、
运行、目录、G3、旧清单和 OpenAPI 组合回归通过；完整 API pytest、全量 Ruff、
strict mypy、OpenAPI manifest/TypeScript 生成、Alembic head `0111` 和
`git diff --check` 通过。下一阶段为 `DM-31`。

## 2026-07-30：DM-30B 质量、Snapshot 与 Release API

- 开放只读 AssetCheckResult、QualityIssue 列表/详情/处置、DatasetSnapshot 列表/详情、候选 Snapshot FitnessEvaluation、AssetRelease 列表与发布目标 API；所有列表使用服务端过滤和筛选绑定 keyset cursor。
- QualityIssue 以 `lock_version` 乐观锁推进，处置不改写关联 AssetCheckResult；豁免只允许 admin，且批准人不能是异常创建人。
- FitnessEvaluation 可明确表达尚未发布的候选 Snapshot。服务端按 DataContract 用途、范围、语义、质量与 degraded 证据计算结果；production 发布要求 admin、固定确认短语、15 分钟内的 allowed 评估，并在发布事务前按原时点重算 hash。
- Release publisher 继续以 generation+lock_version CAS 推进 Head，production 统一经过 `StrictProductionDataGate`；权限、输入、Fitness 阻断和并发冲突映射为稳定错误结构。
- Snapshot DTO 不公开对象存储 URI；目标 route 不依赖 ORM、infrastructure、domain 或旧 DataHub，OpenAPI manifest 与 TypeScript 类型已同步。

验证结果：6 个 DM-30B 专属用例及 Snapshot/Release/G3/全部数据平台/旧清单/OpenAPI 组合回归通过；完整 API pytest、全量 Ruff、394 个 Python 源文件 strict mypy、OpenAPI manifest/TypeScript 生成、Alembic head `0111` 和 `git diff --check` 通过。下一阶段为 `DM-30C`。

## 2026-07-30：DM-30A 自动化与运行 API

- 开放 AutomationPolicy 创建、列表、详情、PATCH 和立即触发，以及 DataRun 手工创建、列表、详情、取消和重跑；创建型命令返回 `202` 并使用 `Idempotency-Key`。
- application 统一角色、研究员所有权、allowed actions、过滤游标和状态机；立即触发形成独立 firing，不推进正常调度游标。
- Run 详情批量聚合 TaskRun、RunPartition 和 ExecutionAttempt，目标 DTO 不暴露 lease token/hash。
- 新增追加式 `ControlAuditEvent`、第 36 个 Repository/UoW 端口、ORM/数据库不可变守卫及 `0111` 迁移；政策与 Run 写操作和审计事实原子提交。
- 同步 OpenAPI manifest 与 TypeScript 类型；目标 route 保持不依赖 ORM、infrastructure 和旧 DataHub。

验证结果：5 个 DM-30A 专属用例及 Run/Automation/Repository/目录 API 组合回归通过；完整 API pytest、全量 Ruff、393 个 Python 源文件 strict mypy、OpenAPI manifest/TypeScript 生成和 Alembic head `0111` 通过。下一阶段为 `DM-30B`。

## 2026-07-30：DM-29 资产与来源 HTTP API

- 新增 HTTP 无关 `DataCatalogService`，统一处理目录读取、Source 控制、权限、allowed actions、过滤、keyset cursor 和稳定错误；route 只映射认证、参数、状态码和目标 DTO。
- 开放资产列表/详情、契约修订、物化定义、Connector、Source 列表/创建/详情/更新、Stream 和健康探测 9 个目标路径。
- Source 的 vault reference 只作为 write-only 输入，响应只返回 `credential_configured`；Connector 只公开 credential field name。operator 可更新非敏感配置和探活，只有 admin 可创建 Source 或轮换凭证。
- 资产详情把 lifecycle、七维 catalog health 和 contextual fitness 分开；没有 release channel/scope 时 fitness 明确为空，不生成虚假默认绿灯。
- Repository 增加目录批量查询：资产列表固定一条 SQL，Connector 与 Stream 固定两条 SQL。新 route 静态禁止 ORM、domain、infrastructure、旧 DataHub 和旧 DTO。
- 同步 OpenAPI manifest、前端生成类型、operator 角色和 G2/G3 边界门禁；目标 schema 使用独立 package，不扩充旧集中 schema 清单。

验证结果：5 个 DM-29 专属用例及 G2/G3/旧清单/OpenAPI 组合回归通过；完整 API pytest、全量 Ruff、390 个 Python 源文件 strict mypy 通过；Alembic head 保持 `0110`。下一阶段为 `DM-30A`。

## 2026-07-30：DM-28 日 K 隔离端到端与 frozen baseline 对账

- 新增 `SourceSelectionDecisionEngine`，来源候选执行结果必须与冻结 policy priority 完整对应。primary 成功优先；fallback 只在 primary 明确 failed 后生效并强制 degraded；cross-check 不替换值，canonical output/schema/row count 不一致会在发布前质量阻断。
- fallback 和不可用 cross-check 形成不含密钥的确定性证据及 decision hash，同一 fallback 详情贯穿 Run summary、Snapshot manifest、research Release fitness evidence 和 QueryReceipt。production 通道仍拒绝 degraded Snapshot。
- `DailyRangePartitionPlanner` 增加受控分区字段与 IANA 时区，正式日 K 使用 Asia/Shanghai `trade_date`，修复 UTC 自然日与交易日边界不一致。
- 新增 DM-00B 日 K 离线对账器：旧 symbol/provider、TuShare 手/千元、缺失 ingested time 与旧精度经过永久 UUID、股/CNY、UTC 三时态和正式 Decimal contract 的显式投影后，difference count 与 approved difference count 均为零。投影规则不是差异豁免，也没有形成旧运行时兼容层。
- 隔离夹具贯通 range、incremental、RawObject replay、primary、fallback、cross-check、DataContract preflight 与正式质量检查；重复逻辑 Run 不重复来源请求或发布，cross-check 差异时发布计数保持为零。
- Release 服务端 fitness evidence 现在显式冻结 `degradation_reasons` 与 `fallback_details`；既有 Snapshot/Release 幂等与查询凭据规则保持成立。

验证结果：10 个 DM-28 来源选择/端到端专属用例及规划、frozen baseline、Run 创建、Snapshot/Release、查询和 G3 组合回归通过；完整 API pytest、全量 Ruff、385 个 Python 源文件 strict mypy、DM-00B 原始 bundle 校验、单 Alembic head `0110` 与 `git diff --check` 通过。下一阶段为 `DM-29`。

## 2026-07-30：DM-27 `cn_a_daily_bars` AssetDefinition

- 新增首个正式目标资产定义，冻结 `instrument_id + trade_date` 主键、`trade_date/known_at/ingested_at` 三时态、未复权价格、人民币和股数口径，以及 Parquet/Zstandard、预览、访问、新鲜度和保留政策。
- TuShare `daily` 与 AKShare `stock_zh_a_hist` 分别保留来源 wire schema 和转换函数；TuShare 的手与千元转换为股和元，两条 transform 输出同一 Decimal Arrow schema 与同一 canonical 值。
- 两条 MaterializationDefinition 都强制冻结 `cn_a_instruments` Snapshot 作为 lookup，按来源标识有效期及 known/ingested decision time 解析永久 `instrument_id`；不从可变证券代码生成所谓永久 UUID。
- 新增可执行的分区非空、必填身份、主键唯一、OHLC 一致性和 scope coverage 检查，建立 research/production QualityPolicy；失败用例确认重复键、非法 OHLC 和范围外记录被阻断。
- 新增部署参数化 SourceSelectionPolicy：TuShare primary、AKShare fallback/cross-check，禁止字段级混源，fallback 必须 degraded 并保存差异证据；新增 production market-calendar 收市后自动化模板。
- 正式定义、transform、evaluator 与测试不导入旧 DataHub、旧 provider、热表或兼容服务；未接 HTTP、Worker/Celery 或生产写入。

验证结果：7 个 DM-27 专属用例及定义编译器、物化、质量、来源、自动化、Connector 和架构组合回归通过；完整 API pytest、全量 Ruff、383 个 Python 源文件 strict mypy 通过；Alembic head 保持 `0110`。下一阶段为 `DM-28`。

## 2026-07-29：G3 数据面里程碑门禁

- 新增可重复执行的 G3 聚合门禁，精确审计 `0109..0110` 四张表、35 个 Repository 端口、G3 应用与基础设施导出面、route/旧 Worker 隔离和未完成标记。
- 用无网络 SourceConnector fixture 贯通 extract → RawObject/ExtractionEvent → 冻结输入 Arrow transform → DataContract preflight/AssetCheck → canonical Parquet → DatasetSnapshot → production AssetRelease → 有界 DuckDB query/签名 QueryReceipt。
- 枚举 11 个 durable commit 边界：Raw intent DB、Raw object store、Raw object-committed DB、Raw finalize DB、canonical Parquet store、canonical manifest store、canonical DB、Snapshot manifest store、Snapshot DB、Release DB、QueryReceipt DB。每一处都实际注入 Worker 退出并从持久状态重启，最终事实精确一次且 staging 清空。
- 聚合流程发现并修复两个跨阶段缺口：Raw intent 已提交后重试不再另建并遗留 staging；AssetMaterialization 与 CanonicalPartition 统一冻结实际 Arrow schema hash，使 SnapshotResolver 不会把真实 canonical 产物误判为 schema 漂移。
- 为兼容宿主机与容器 cryptography 类型信息差异，Ed25519 公钥导出使用显式局部 `bytes` 类型；稳定既有研究中心异步回测断言，避免容器调度速度影响完整验证。
- 仍未接 HTTP、旧 Celery Worker、生产对象/导出存储或生产写入；G3 完成不代表生产切换许可。

验证结果：15 项 G3 聚合用例、全部数据平台与旧模块隔离测试、宿主机和隔离 PostgreSQL/Redis 完整 API pytest、API Ruff、381 个源文件 strict mypy、Web ESLint/TypeScript/378 个 Vitest/Next.js production build、CLI、四环境 Compose 配置、SQLite `head → 0108 → head`、单 Alembic head `0110` 与 `git diff --check` 全部通过。下一阶段为 `DM-27`。

## 2026-07-29：DM-26C 查询、导出、健康与适用性内核

- 新增 `RepositorySnapshotResolver`：支持固定 Release、固定 Snapshot+channel 和 channel 选择器；按 decision time 解析当时可见的最高 generation，长查询只使用这一次解析结果，不重新读取可变 head。
- 解析时重新闭合 DataAsset、精确 DataContract revision/hash、Release 前驱、Run、committed AssetMaterialization、完整 CanonicalPartition 清单、行/字节/文件统计和 Arrow schema，任何缺失或漂移均失败关闭。
- 新增 DuckDB `SnapshotQueryPort` 与 `PointInTimeQueryPort`。字段必须来自 DataContract，scope 必须被 Snapshot 覆盖，purpose/access/normalization、preview、行数和扫描字节均有硬上限；本地 locator 限定存储根，读取前复核 Parquet byte size 与 SHA-256。
- PIT 查询同时执行 effective range、`known_at <= decision_time`、`ingested_at <= decision_time`，再按不含 known/ingested 的事实版本键选择最新修订。结果使用规范化 Arrow IPC 计算稳定 hash，并由统一服务写入同一固定版本的签名 QueryReceipt。
- 新增受审 Arrow/Parquet 导出：只接受公钥验签成功且版本、行数、结果 hash 与内存表一致的 QueryReceipt，artifact 与审计 manifest 均不可覆盖；本地 store 仅用于开发测试。
- 新增 contract/source/freshness/coverage/quality/release/pipeline 七维 AssetHealth；`ContextualFitnessEvaluator` 每次要求 purpose、scope、decision time 和 semantics，`StrictProductionDataGate` 只接受 production、非降级且明确 allowed 的风险/绩效/交易评估。
- 本阶段不接 HTTP、Worker/Celery、旧 DataHub、生产对象/导出存储或生产写入。

验证结果：11 个 DM-26C 专属用例及查询/血缘/发布/Repository/架构组合回归通过；宿主机和隔离 PostgreSQL/Redis 完整 API pytest、全量 Ruff、381 个 Python 源文件 strict mypy、单 Alembic head `0110` 与 `git diff --check` 全部通过。下一阶段为 `G3` 数据面里程碑门禁。

## 2026-07-29：DM-26B LineageEvent 与 QueryReceipt 内核

- 新增 `SnapshotLineageRecorder`，从目标 Snapshot 递归解析上游 Snapshot，核对 Run、committed 物化、canonical 分区、Source/SourceStream revision、成功 ExtractionEvent 与 RawObject 内容哈希，形成 OpenLineage 对齐的 COMPLETE 事件；任一证据缺失或漂移均失败关闭。
- LineageEvent 使用由 Snapshot 稳定派生的事件 ID 和确定性内容哈希；数据库失败不留下事实，同一 Snapshot 重试可精确复用，既有同 ID 异内容被识别为冲突。
- 新增 `QueryConsumptionRecorder`，由服务端解析实际 Release/Snapshot，冻结用途、范围、决策时点、语义、字段、generation、manifest/query/result hash、消费者和质量证据。风险、绩效、交易只接受 production Release，范围越界或 production degraded 均拒绝。
- QueryReceipt 持久化策略把正式消费与受控 research 预览明确分离：正式消费必须追加持久化，`data_preview`/`agent_preview` 只签名并短暂返回，不伪装成正式审计事实。
- 新增 Ed25519 签名与独立公钥验签适配器；签名绑定 receipt hash、算法、稳定 `key_id` 和签名时间，私钥只驻留写进程内且不会进入 repr、回执或日志。
- 本阶段不实现 DM-26C 的 SnapshotResolver、查询端口、DuckDB、导出、健康/适用性，不接 HTTP、Worker/Celery、旧 DataHub 或生产对象存储。

验证结果：10 个 DM-26B 专属用例及 51 个 Lineage/Receipt/Snapshot/Release/架构专项回归通过；宿主机和隔离 PostgreSQL/Redis 完整 API pytest、全量 Ruff、375 个 Python 源文件 strict mypy、单 Alembic head `0110` 与 `git diff --check` 全部通过。下一阶段为 `DM-26C`。

## 2026-07-29：DM-26A Snapshot 与 Release 内核

- 新增 `DatasetSnapshotCreator`：逐项闭合 Run、committed AssetMaterialization、CanonicalPartition 与上游 Snapshot 内容引用；契约、定义、coverage、三时态、计数、schema、来源、质量和降级信息均从持久事实派生，调用方不能自行伪造。
- Snapshot manifest 使用 canonical JSON，领域 `manifest_hash` 与物理 SHA-256 强制一致；本地 store 通过 staging + hard-link 向 `snapshots/manifests/sha256` 提交不可覆盖对象。数据库提交失败后同 snapshot_id 可复用内容，ID、URI 和 created_at 不进入逻辑 hash。
- 新增 `AssetReleasePublisher`：服务端构造绑定 Snapshot hash 的质量门证据，非明确 `blocked=false` 不得发布，production 额外拒绝 degraded；research 可保存完整 fallback 证据后发布降级 Snapshot。
- Release 只追加严格相邻 generation；首次发布依赖唯一 Head，后续以 expected generation 与 lock version 双重 CAS 推进。并发占用与 stale head 收敛为稳定冲突，相同 release_id 精确幂等重放。
- 本阶段不实现 DM-26B 的 LineageEvent/QueryReceipt，不接 HTTP、Worker/Celery、旧 DataHub 或生产对象存储。

验证结果：6 个 DM-26A 专属用例及 41 个 Snapshot/Release/Canonical/架构组合回归通过；宿主机和隔离 PostgreSQL/Redis 完整 API pytest、全量 Ruff、373 个 Python 源文件 strict mypy 与单 Alembic head `0110` 全部通过。下一阶段为 `DM-26B`。

## 2026-07-29：DM-25 Contract/AssetCheck、canonical commit 与 quarantine

- 新增 `ArrowContractPreflight`，严格映射 DataContract 到 Arrow schema；字段数量/顺序、类型、nullable、实际 null、UTC 三时态或动态 metadata 不符时，在任何对象存储写入前失败。
- 新增封存的 `AssetCheckEvaluatorRegistry`、四个通用 evaluator、代码评审式专属 evaluator 扩展点及用途质量门禁；检查异常形成脱敏 error 事实，typed findings、metrics 和 evidence 均不可变。
- 新增命令层 `CanonicalCommitService`，逐项核对 contract definition/schema hash、policy hash、materialization definition hash、check revision 与 target；检查通过写 `canonical`，阻断或 required evaluator error 写物理隔离 `quarantine`。
- 新增本地内容寻址 canonical store，以 staging + hard-link 原子提交不可覆盖的 Parquet 和 partition manifest；Parquet 固定写 contract metadata，重复内容安全复用。
- AssetCheckResult、CanonicalPartition 与 AssetMaterialization 两段 CAS 在同一 UoW 提交；数据库失败不产生可见事实，同 partition_id 可恢复。quarantined 物化不能进入 Snapshot；修复使用新输入、新物化和新 partition，旧文件不覆盖。
- 本阶段没有实现生产对象存储、Snapshot/Release、查询、HTTP 或 Worker/Celery 接线，也不导入或兼容旧 DataHub/provider/adapter。

验证结果：8 个 DM-25 专属用例及 Contract/Quality/Materialization/Snapshot/Repository/架构组合回归通过；宿主机和隔离 PostgreSQL 完整 API pytest、全量 Ruff、371 个 Python 源文件 strict mypy、单 Alembic head `0110` 与 `git diff --check` 全部通过。下一阶段为 `DM-26A`。

## 2026-07-29：DM-24 Materialization runner

- 新增显式注册并封存的 `TransformRegistry`；执行时同时核对 `transform_ref`、version 与 code hash，禁止 import path、用户代码和按 asset key 分支。
- `MaterializationRunner` 精确解析 Run 冻结的 definition/hash、DataContract、scope、RawObject/Snapshot 引用、关闭参数与固定时钟；RawObject 加载后重算 byte size/content hash，Snapshot 校验 schema/row count，transform 只收到只读内存 payload/Arrow batch，不收到 Session、Connector、对象存储、repository 或 release head。
- 输出只接受同 schema 的 `pyarrow.RecordBatch`，coverage 与 lineage 必须完整匹配冻结上下文；max rows、max output bytes、memory 和 timeout 超限失败关闭，并形成 Arrow schema hash、output hash、parameter hash 与资源指标。
- deterministic definition 可使用相同冻结输入、参数和时钟双跑，比较 Arrow 内容、coverage、lineage、metrics 和 findings；TuShare 与 AKShare fixture 通过不同字段映射生成同一日 K Arrow contract。
- 本阶段没有实现 schema preflight、AssetCheck、canonical commit、quarantine、Snapshot/Release、HTTP 或 Worker/Celery 接线，也不导入或兼容旧 DataHub/provider/adapter。

验证结果：14 个 DM-24 专属用例及 Materialization/Connector/架构组合回归通过；宿主机和隔离 PostgreSQL 完整 API pytest、全量 Ruff、367 个 Python 源文件 strict mypy、单 Alembic head `0110` 与 `git diff --check` 全部通过。下一阶段为 `DM-25`。

## 2026-07-29：DM-23 AKShare SourceConnector

- 用新协议发布 `akshare` 与 `stock_zh_a_hist` revision 1；和 TuShare 共享 `equity_daily_bar` capability 与统一错误语义，但保留单证券日期范围、无服务端分页、中文源字段及 pandas split JSON 原始正文。
- 请求被限制为一个 6 位 symbol、完整有效日期和最多 366 天范围，禁止 cursor、凭证、复权及未知配置；1 request/second 明确是平台安全限流政策。
- 新增可注入 `AkshareTransport` 和生产 `AkshareSdkTransport`，冻结已锁定 SDK `1.18.63`、官方函数参数、DataFrame 确定性序列化、timeout 与 16 MiB 上限；空 DataFrame 作为合法 empty 交付。
- HTTP 403/429、retry-after、timeout、未知异常、SDK/API/版本、split envelope、字段、行类型、证券和日期范围漂移均形成统一 failed `RawEnvelope`；上游异常正文不泄漏。
- 新实现不导入旧 `AKShareProvider`/DataHub、数据库、对象存储或业务资产，也不在 Connector 内提前把 AKShare raw 转成 TuShare/canonical 结构；同时补齐 TuShare 对未声明 transport 异常的安全收敛。

验证结果：12 个 DM-23 专属无网络用例及 DM-21/22、Source、架构组合回归通过；宿主机和隔离 PostgreSQL 完整 API pytest、全量 Ruff、366 个 Python 源文件 strict mypy、单 Alembic head `0110` 与 `git diff --check` 全部通过。下一阶段为 `DM-24`。

## 2026-07-29：DM-22 TuShare SourceConnector

- 用全新 provider-neutral 协议发布 `tushare` Connector 与 `daily` Stream revision 1；冻结官方 HTTPS endpoint、基础日 K 字段、6000 行页上限、offset 分页、超时、重试、限流、许可和保留政策。
- 新增可注入 `TushareTransport` 与受控 `HttpxTushareTransport`；token 只进入瞬时 JSON body，禁止出现在 URL、header、repr 或稳定错误中，同时拒绝重定向、非官方地址和超过 16 MiB 的响应。
- Connector 规范化单日/日期范围和 TuShare 股票代码，完整保留原始响应，输出请求指纹、分页、配额、限流、source request/event time 与 schema fingerprint；权限、429、超时、无效响应和 schema drift 均映射为统一 failed `RawEnvelope`。
- 新增冻结离线响应 fixture，复用 DM-21 契约 runner 验证两页分页、empty、2002 权限、429/retry-after、timeout、schema drift 和 token 脱敏；静态检查确认不导入旧 provider/DataHub、TuShare SDK、数据库、对象存储或业务资产。

验证结果：9 个 DM-22 专属用例及 Connector/Source/架构组合回归通过；宿主机和隔离 PostgreSQL 完整 API pytest、全量 Ruff、365 个 Python 源文件 strict mypy、单 Alembic head `0110` 与无真实网络测试全部通过。下一阶段为 `DM-23`。

## 2026-07-29：DM-19 分区规划、watermark 与配额

- 新增受控 `PartitionPlannerRegistry` 和 UTC 日规划器，覆盖 `incremental/range/partitions/replay`；规划重新校验冻结 definition hash 与 Source/Stream 版本，范围同时受 1000 分区上限、政策配额预算和 Run execution budget 约束。
- 新增 Source/Stream 当前窗口配额账户与只追加账本，记录预留、拒绝、provider remaining/reset、backoff 和 circuit 证据；硬限制将 Run 置为 `WAITING_QUOTA`，手工运行不能绕过，重试不重复预留。
- 新增安全 checkpoint 提交器，只有 Task、RunPartition、live Attempt lease 与持久 RawObject/ExtractionEvent 证据一致时才同步推进；同一页重试复用已提交 checkpoint。
- 新增发布后 watermark 推进器，必须存在上下文一致的 `AssetRelease → DatasetSnapshot → DataRun`；位置只前进，回补不倒退，replay 永不改写历史。
- `0109` 新增 `data_watermarks`、`source_quota_accounts`、`source_quota_ledger_entries` 及 CAS/不可变 trigger，Repository/UoW 契约增至 34 个；未接旧 DataHub、provider、HTTP、Celery 或生产写入。

验证结果：DM-19 8 个专属行为/迁移用例、迁移/G1/G2/Run/Task 组合回归与宿主机、隔离 PostgreSQL 完整 API pytest 通过；Ruff、357 个 Python 源文件 strict mypy、单 Alembic head、SQLite `head → 0108 → head` 和 `git diff --check` 通过。下一阶段为 `DM-20`。

## 2026-07-29：G2 数据控制面里程碑门禁

- 新增 G2 聚合验收，精确核对 `0104..0108` 的五张控制面表、DM-18 三个索引及其列、空值、主键、唯一约束、外键、索引和 PostgreSQL partial unique predicate；SQLite 与 PostgreSQL 均验证 `head → 0103 → head`。
- Repository 契约矩阵覆盖 31 个端口及其 SQLAlchemy 实现；架构检查继续禁止 HTTP route 和旧 Celery Worker 导入新 application/infrastructure，也禁止薄 Worker runtime 直接依赖 ORM、SQLAlchemy 或 Celery。
- 无网络聚合流程贯通 CreateRun、outbox CAS 领取/发布、Task lease 失效、retry、接管和成功；PostgreSQL 真实并发验证双 Automation evaluator 只创建一个 Run/AutomationFiring，双 Worker 只有一个领取者，故障后仍复用同一 Run/Task 并追加第二个 Attempt。
- 门禁发现并修正 DM-16 三个索引名、G2 两个唯一约束名及遗漏的 Outbox Repository 契约登记。该阶段没有接入旧 DataHub、HTTP、消息队列/Celery 生产执行、Connector 数据面或生产写入，下一阶段为 `DM-19`。

验证结果：G2 SQLite/PostgreSQL 聚合门禁、全部数据平台与旧模块清单回归、完整 API pytest、Ruff、严格 Mypy、单 Alembic head、`git diff --check` 和仓库级 `./scripts/wealth-quant test verify` 全部通过。

## 2026-07-25：标准事件回测冻结公司行动 research Snapshot

- 标准 deterministic 回测在执行前解析公司行动 `research` Release，并支持请求显式选择已发布的历史 Snapshot。公司行动属于稀疏产品，Snapshot 必须证明完整回测区间，即使区间内只有一天发生事件也不能只发布事件当天；质量或覆盖不满足时 API 返回 `409`。
- 服务按永久证券身份、回测区间和区间结束知识截止经 DuckDB 读取具体公司行动行，并与兼容热投影做规范化 hash 双读；任一漂移停止回测。首个 research Release 尚未建立时明确记录 `legacy_hot_projection`，保留迁移期兼容。
- 事件引擎不再自行查询另一组公司行动事实，而是只消费已冻结行；价格继续固定为 `raw`，现金应收/到账和整股证券变化只由 `raw-corporate-action-ledger-v1` 处理一次。`BacktestRun.rule_snapshot` 保存 Snapshot/Release、manifest、查询范围、知识截止、双读 hash 和使用角色。
- 公司行动 Pipeline 血缘新增 `backtest_run` 消费者，数据工作区显示“事件回测”中文类型。显式 Snapshot、真实事件会计、热投影漂移和区间覆盖失败关闭均进入自动化回归。本阶段复用 `rule_snapshot` JSON，不新增数据库迁移。

验证结果：后端 886 项中 885 项通过、1 项可选 Qlib 环境用例跳过，306 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 54 个测试文件 / 378 项用例、ESLint、TypeScript 和 Next.js production build 通过；OpenAPI manifest、生成 TypeScript 类型和 `git diff --check` 均已同步通过。Chrome 图形化验收确认公司行动 Pipeline 血缘显示 Snapshot/Release、1 个下游消费者及“事件回测 · BacktestRun 短 ID”，控制台为 0 error、0 warning；隔离的临时账号、SQLite、API/Web 服务已清理。

## 2026-07-25：再平衡与订单冻结复权及公司行动数据产品证据

- 新增通用参考事件数据应用能力，统一解析复权因子与公司行动最新 `production` Release、通过 DuckDB 读取 Snapshot、按永久证券/决策窗口/知识截止与兼容热投影做规范化 hash 双读，并可在后续审批阶段重放冻结查询。绩效原有冻结逻辑改为复用该能力，保留既有估值角色和错误边界。
- 再平衡按实际流动性样本窗口冻结两类参考事件证据；`RebalanceProposal.dataset_query_summary` 保存 Snapshot/Release、manifest、窗口、知识截止、证券集合、双读 hash 和 `raw_price_plus_corporate_action_ledger` 口径。批准与转单时若数据内容漂移或当前 Release 已换代，旧建议失败关闭。
- 订单草稿从建议原样继承证据；手工或继承订单执行风控时按单证券最近两根实际价格证据重新冻结。订单批准和提交会重放同一查询，真实 production 还要求两类引用均为 Snapshot 模式。复权因子仅证明原始交易价口径，公司行动产品只证明来源事实，实际账户变化仍只来自公司行动账本。
- 复权因子与公司行动 Pipeline 的反向血缘新增再平衡建议和订单草稿消费者；血缘消费者时间排序统一按时间戳，避免 SQLite/驱动返回有时区与无时区时间混排时报错。本阶段复用既有 JSON 证据字段，不新增迁移。

验证结果：定向回归覆盖订单冻结口径、再平衡到订单的精确继承、两类 Pipeline 的建议/订单消费者反查、Snapshot/热投影双读和 Release 换代失败关闭；后端 885 项中 884 项通过、1 项可选 Qlib 环境用例跳过，306 个 Python 源文件严格 Mypy 与全量 Ruff 通过，`git diff --check` 通过。本阶段未修改前端界面，无需重复执行前端构建与图形化验收。

## 2026-07-25：绩效冻结复权因子与公司行动数据产品证据

- 日度绩效模型升级为 `close-to-close-lot-ledger-v8`。重建在冻结最近两条原始收盘价后，按相同证券、日期范围和绩效日知识截止，解析复权因子与公司行动最新 `production` Release，经 DuckDB 读取具体 Snapshot，并分别与兼容热投影做规范化 hash 双读；任一漂移均失败关闭。
- 绩效计算口径继续保持 `raw_close_plus_corporate_action_ledger`：复权因子只证明原始价格口径，不参与二次调价；公司行动 Snapshot 证明来源事实，不替代不可变 entitlement、账本事件和 FIFO 批次分配，避免重复派息、送转或复权。
- `PerformanceDaily.data_lineage` 新增 `adjustment_factor_dataset`、`corporate_action_dataset`、读取模式、Release 代次、manifest hash、查询范围、双读 hash 和估值角色。两个数据产品的 Pipeline 血缘现可反查实际日度绩效消费者；审计日志同时保存两类 Snapshot ID。首个 Release 尚未建立时显式记录兼容模式，不伪造 Snapshot。
- 修正数据产品点时测试夹具，显式冻结 2026-07-24 的知识时间，避免测试执行日变化后把后来摄取数据错误视为历史已知；生产 PIT 截止没有放宽。

Chrome 补验已覆盖 `cn_a_adj_factors` 与 `cn_a_corporate_actions` 产品页：桌面端确认产品专属来源、证券范围、日期范围和空数据状态；iPhone 12 Pro `390×844` 下两页均为 `scrollWidth = clientWidth = 390`，控制台最终为 0 error、0 warning。临时 SQLite、API/Web 服务和验收账号已随临时数据库清理。

验证结果：后端 885 项中 884 项通过、1 项可选 Qlib 环境用例跳过，305 个 Python 源文件严格 Mypy 与全量 Ruff 通过；新增定向回归覆盖绩效复权/公司行动 Snapshot 双读、兼容模式、估值角色和两个 Pipeline 的绩效消费者反查。`git diff --check` 通过。本阶段未修改前端代码，沿用上述 Chrome 补验，不重复执行前端单测与 production build。

## 2026-07-24：数据产品与不可变 Snapshot 首条纵向切片

- 新增 `DataProductSpec`、`DataSourcePolicyVersion`、`DataPipelineRun/StepRun`、`DataRawObject`、`CanonicalPartition`、`DataQualityCheckResult`、`DatasetSnapshot/Partition`、`DatasetRelease` 和 `DataOutboxEvent` 持久化模型及迁移 `20260724_0085`。
- 数据产品命令在同一事务创建通用 `JobRun`、领域 Pipeline 和 outbox；Data Scheduler 每分钟发布待处理事件，Data Worker 复用现有任务状态机和对象存储执行。重复 `Idempotency-Key` 复用同一运行，不重复创建领域结果。
- `cn_a_daily_bars` 的 `snapshot` 模式从现有 canonical 热表生成 Zstandard Parquet、分区 hash、质量证据和 manifest；非空、主键唯一与 OHLC 一致性全部通过后才追加不可变 Snapshot 和 release generation。
- 新增产品工作区、产品详情、Pipeline、Snapshot、Release 和有界 Parquet 预览 API；前端数据中心调整为产品、来源、Pipeline 运行、质量、Snapshot 与发布五个工作区，并保留旧 `/data/items` 深链兼容。
- 增加 `incremental`、`backfill` 与 `replay`：Data Worker 按受控范围调用 TuShare/AKShare raw adapter，先提交对象存储 `DataRawObject`，再标准化并更新兼容热投影；replay 只引用既有 raw。迁移 `20260724_0086` 以 `CanonicalPartitionInput` 固定 raw 到 Parquet 的多对多输入血缘。
- `SnapshotQueryPort` 改由 DuckDB 对 Parquet 执行证券、日期与行数条件下推；新增生产 Release 覆盖门禁、Pipeline 血缘和条件查询 API。前端增加获取 Pipeline 表单与 RawObject、Parquet、Snapshot、Release 血缘对话框。
- 迁移 `20260724_0087` 为旧 `DataJob` 增加唯一 `pipeline_run_id`。旧日 K API 无论 `execute_now` 取值都只创建统一异步 Pipeline；Worker 回写兼容任务的运行、完成、失败、计数和血缘，统一取消同时终止 JobRun、Pipeline、兼容 DataJob 和待发布 outbox。
- A 股 bootstrap 的日 K 步骤改为异步入队并返回 `queued`；前端旧数据项入口和 TuShare/AKShare 能力目录不再宣称日 K“立即执行”，统一显示“数据产品 Pipeline”，旧失败任务仍可按 `trade_date` 兼容重试。
- 迁移 `20260724_0088` 为 `ResearchRun` 增加实际数据产品 Snapshot/Release、读取模式和查询摘要。Python 回测、参数扫描、向量化扫描、滚动验收及 Qlib 在入队前冻结 `research` Release，Worker 经 DuckDB 读取具体 Snapshot 并与兼容热投影逐值双读；不一致时失败关闭。研究 manifest、研究运行和 Pipeline 血缘现在可互相追溯，前端显示实际 Snapshot 或明确的兼容模式。
- 迁移 `20260724_0089` 为 `RiskSnapshot` 增加实际数据产品 Snapshot/Release、读取模式和查询摘要。组合风险默认冻结 `production` Release，DuckDB 行情与兼容热投影逐字段一致后才计算；显式 Snapshot 必须属于 production。Pipeline 血缘现在可反查研究与风险消费者，风险页和目标风险证据显示实际 Snapshot 或明确的兼容模式。
- 迁移 `20260724_0090` 为 `PerformanceDaily` 增加实际数据产品 Snapshot/Release、读取模式和查询摘要。日度绩效重建把账本快照与行情 production Snapshot 同时冻结，经 DuckDB 按永久证券选择最近两条有效收盘价，并与兼容热投影做数值规范化 hash 对账；漂移时失败关闭。复盘页显示实际 Snapshot，Pipeline 血缘可反查“日度绩效”消费者。
- 迁移 `20260724_0091` 为 `RebalanceProposal` 和 `OrderPlan` 增加实际数据产品 Snapshot/Release、读取模式和查询摘要。再平衡估值与流动性窗口经 DuckDB 读取 production Snapshot，并与兼容热投影按规范化 OHLCV hash 对账；订单草稿继承同一版本，预检查禁止切换，真实 production 批准和提交缺少当日 Snapshot 时失败关闭。交易页显示实际 Snapshot，Pipeline 血缘可反查“再平衡建议”和“订单草稿”消费者。
- `cn_a_trade_calendar` 与 `cn_a_trading_statuses` 进入相同产品契约：TuShare 原始响应先写不可变 RawObject，再生成完整日历或逐证券点时基线、兼容热投影、Parquet、产品专属质量结果、manifest、Snapshot 和追加式 Release；两类产品支持 incremental/backfill/replay/snapshot，DuckDB 查询按 `trade_date` 或 `effective_at` 下推。
- 迁移 `20260724_0092` 为 `RebalanceProposal` 和 `OrderPlan` 增加 `market_state_dataset_refs`。再平衡同时冻结日 K、交易日历和停复牌 production Snapshot，订单草稿继承同一组证据；手工订单风控也会绑定两类市场状态产品。真实 production 批准/提交在引用缺失、质量失败、双读漂移或当前 Release 换代时失败关闭。
- 数据产品前端按产品契约决定是否要求证券代码及可选 provider；再平衡和交易计划页分别展示日 K、交易日历和交易状态三个 Snapshot 短 ID，市场状态 Pipeline 血缘可反查建议和订单消费者。
- `cn_a_adj_factors` 与 `cn_a_corporate_actions` 进入相同产品契约。复权因子支持 TuShare/AKShare，检查正数、版本唯一与永久证券身份；公司行动使用 TuShare，保存来源事件修订和点时时间，并以请求边界发布可证明的零事件区间。两者均支持 raw 获取/重放、Parquet、Snapshot/Release、DuckDB 条件查询和兼容热投影写入。
- 组合风险新增复权因子与公司行动 production Release 解析、DuckDB Snapshot 读取和热投影规范化 hash 双读；漂移时失败关闭，引用及双读证据进入 `RiskSnapshot.data_lineage`，Pipeline 血缘可反查风险消费者。尚无首个 Release 的迁移环境分别保留显式兼容模式。
- 研究任务入队时除日 K 外，新增复权因子 `research` Release 冻结。系统生成下一交易日收益标签时按研究截止知识时间通过 DuckDB 读取具体复权 Snapshot，并与热投影逐版本 hash 双读；漂移时任务停止。复权引用进入 `ResearchRun.dataset_query_summary` 和研究 manifest，对应 Pipeline 可反查研究消费者。
- `/market-data/adjusted-bars` 的 `qfq/hfq` 新增 `factor_snapshot_id` 与 `factor_release_alias` 选择；存在 Release 时使用相同复权 Snapshot 双读门禁，响应显式返回 Snapshot、Release、读取模式和匹配状态。`raw` 不绑定复权因子，未建立 Release 时明确标记兼容热投影。

验证结果：第二阶段新增 backfill/raw/血缘/DuckDB/replay/production gate 后端用例及前端获取/血缘用例；第三阶段新增旧日 K API、bootstrap 入队、状态回写、取消和前端异步语义回归；第四阶段新增研究引用冻结、DuckDB Snapshot 读取、双读失败关闭及反向消费者影响分析回归；第五阶段新增风险 production 引用冻结、永久证券映射、双读失败关闭和风险消费者反查回归；第六阶段新增绩效 production 引用冻结、最近收盘价选择、Decimal 规范化双读、漂移失败关闭和绩效消费者反查回归；第七阶段新增交易 production 引用冻结、估值/流动性双读、订单继承、真实提交门禁及交易消费者反查回归；第八阶段新增交易日历/停复牌获取、完整基线、产品质量门、DuckDB 双读、Release 换代门禁及三 Snapshot 前端展示回归；第九阶段已新增复权因子/公司行动获取、事件型零记录覆盖、产品质量、DuckDB 查询和风险双读回归。OpenAPI manifest 与生成类型已同步，迁移 head 仍为 `20260724_0092`，因为本阶段复用既有产品元数据和风险血缘 JSON，不新增表或列。

第十阶段接入研究复权消费与复权行情 Snapshot 契约后重新执行全量基线：后端 885 项中 884 项通过、1 项可选 Qlib 环境用例跳过，305 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 54 个测试文件 / 378 项用例、ESLint、TypeScript 和 Next.js production build 通过；OpenAPI manifest、生成 TypeScript 类型和 `git diff --check` 均已同步通过。该阶段遗留的产品页图形验收、绩效以及交易侧复权/公司行动消费绑定已于 2026-07-25 完成；旧 bootstrap/任务入口、跨运行 raw 去重和研究公司行动仍是后续工作。

## 2026-07-23：前端功能职责、入口与产品文案收敛

- 以“今日总览 + 研究、交易、复盘、数据、设置五个任务中心”重新核对全部页面职责；保持研究证据、计划审批、订单执行、成交事实、交易复盘和绩效归因的边界，不新增重复入口或第二套业务事实。
- 新增唯一的工作区定义，集中维护 26 个二级页面的名称、职责说明和兼容别名；侧边栏、面包屑、中心页说明和工作区标题从同一来源生成，补齐“数据证据”面包屑，减少导航与页面文案漂移。
- 今日总览保留按阻断优先级组织的页面内操作，不再重复展示全局“今日操作”栏；其他中心继续按当前任务调整数据核验、风险检查、交易计划和收盘复盘的优先顺序。
- 将实际承担成交、执行偏差和错误记录的“交易归因”统一更名为“交易复盘”，与绩效分析中的收益、风险、费用、基准和周期归因分开；将“闭环”等抽象表述改为“流程”“待完成事项”“待办事项”等可验证状态。
- 系统功能地图补齐“数据证据”页面及交易复盘边界，首页节奏说明改为更符合中低频投资事实的“日级流程”。

验证结果：前端 ESLint、TypeScript、53 个测试文件 / 371 项用例、Next.js production build、UI 结构扫描和 `git diff --check` 通过。Chrome 真实验收覆盖登录、今日总览、研究数据证据、交易计划、订单执行、交易复盘与绩效分析的导航和职责文案；`390px` 视口满足 `scrollWidth = clientWidth = 390` 且页面仅有一个 H1，刷新后控制台无应用错误。临时 development 验收账号、会话、角色和审计记录已清理。

## 2026-07-23：前端页面布局与组件视觉基线统一

- 新增统一的页面容器、纵向节奏和等高卡片网格，收敛首页、今日总览、研究、交易、复盘、数据、设置、认证和标的详情的最大宽度、内边距、卡片高度、阴影、圆角与标题层级。
- 首页首屏双卡片改为同一等高网格，“面向技术型量化交易者的中低频投资系统”和“登录后进入今日总览”在桌面端上下边界一致；工作区统一使用 `PageIntroCard`、`WorkspacePanel`、`PageStack` 和 `CardGrid`。
- `Card` 基础组件统一间距与纵向伸展规则，支持语义化标题元素；补齐研究“数据证据”导航、设置工作区返回入口和标的详情单一 H1，并清理业务组件中的旧式间距类及表单标签可访问性偏差。

验证结果：前端 ESLint、TypeScript、53 个测试文件 / 369 项用例、Next.js production build 与 `git diff --check` 通过；桌面端核验 30 个独立视觉页面、14 个历史入口和 2 个数据动态路径，移动端核验 9 个代表性页面，均无页面级横向溢出。Chrome 真实验收覆盖登录、今日总览、数据项和策略验证的导航交互与视觉布局；临时 development 验收账号、会话、角色和审计记录已清理。

## 2026-07-23：QMT/PTrade 只读 agent 安全控制面

- 新增 QMT 与 PTrade 两个独立 ASGI agent 入口，复用固定 `/health` 和标准账户快照协议；按供应商隔离至少 32 字符的内部 token、非空账户白名单、SDK 可见账户、登录状态和现金/持仓/订单/成交覆盖证据。
- agent 拒绝数据库、PostgreSQL、Redis、JWT、Celery、Research、制品存储、券商凭证主密钥及核心回调密钥环境变量；不导入核心 DB、ORM、service、worker 或研究模块。健康响应只暴露账户数量，快照账户身份、时区或覆盖声明无法证明时返回 502。
- production 的账户绑定、L2 准入和提交安全检查新增 QMT/PTrade 运行时白名单；遗留 IBKR/Futu 或其它 broker type 即使误开全局交易开关也不能重新进入真实写入路径。
- 当前默认 SDK provider 明确返回不可用；两家原生 SDK bridge、真实账户样本、订单写入和现场影子运行仍未完成，真实交易继续关闭。

验证结果：新增 agent、主动补拉、账户绑定、影子准入和提交安全门定向回归 31 项通过；后端全量 871 项中 870 项通过、1 项可选 Qlib smoke 跳过，293 个 Python 源文件 Ruff 与严格 Mypy 通过；`git diff --check` 通过。

## 2026-07-23：本地生产发布基线预验收

- 使用隔离 PostgreSQL 与 Redis 执行 `./scripts/wealth-quant test verify`，Ruff、289 个 Python 源文件严格 Mypy、后端全量 pytest、前端 ESLint、TypeScript、53 个测试文件 / 369 项用例、Next.js production build、CLI 与 Compose 配置测试全部通过；Linux arm64 仅显式跳过没有上游 wheel 的可选 Qlib smoke，Qlib production sandbox 继续限定 `linux/amd64` 并失败关闭。
- API 测试镜像补齐跨端契约测试需要的 Web 源码；IBKR 历史账单 fixture 改为按 entitlement 日期生成，避免固定日期随时间漂移导致安全匹配测试失真，未放宽账单匹配或对账门禁。
- 当前源码成功构建 `wealth-quant-api:production-20260723-verify` 与 `wealth-quant-web:production-20260723-verify`；API 镜像固定 `10001:10001`，Web 镜像固定 `node`（uid 1000），两者均通过只读根文件系统启动身份检查。
- 进一步用只读根文件系统真实启动 API 时发现 production `CMD` 仍通过 `uv run` 创建 home 缓存；现已改为直接执行冻结的 `.venv/bin/uvicorn`。包含 connector 控制面后的镜像 `wealth-quant-api:production-20260723-connector`（`sha256:3c6aea21ced92f653c1520405282a3308f94bd2ac2db409e497423e13bd131fa`）以 uid/gid `10001:10001` 在只读根文件系统和独立 `/tmp` 下成功启动并返回健康投影。
- 空库迁移完成升级至 `20260721_0084`、回退一版并再次升级；开发栈 API、Web 与 Data/Research/Broker Worker 健康；发布脚本语法、CLI、Compose 配置及 PostgreSQL、ClickHouse、MinIO 备份恢复 dry-run 均通过。

本轮结论仅为本地发布基线通过，不等同于目标环境上线验收。仓库没有真实 `.env.staging` / `.env.production`、目标 secret manager、镜像仓库、PostgreSQL、Redis、S3、Caddy、备份恢复介质、Sandbox Gateway 或 QMT/PTrade Windows agent，因此 staging/production 现场迁移、路由、权限、可观测性、恢复和券商联调仍未完成；真实交易开关继续关闭。

## 2026-07-21：F1/F2/F3 首批架构收敛切片

- DataHub 数据任务创建、原始参数派生、provider 选择、立即执行和 A 股 bootstrap 从 `api/v1/data.py` 下沉到 application command/use case；HTTP route 不再直接执行 SQL、提交事务或调用数据任务引擎。既有 `/api/v1/data/*` 路径、状态码、错误正文、任务哈希和执行结果保持兼容，架构测试新增回流门禁。
- DataHub 的 provider/dataset/维度静态目录迁入 `datahub/catalog`，overview 与 dimensions 的状态、SLA、质量和主备源投影迁入 application query；两个 route 现在只注入会话并返回 use case 结果，`api/v1/data.py` 由约 3,900 行收敛到约 670 行。
- 再平衡工作区按稳定业务对象拆出默认交易成本/风险表单模型、目标风险证据视图、批量审批、换汇需求和建议复核，主面板由约 4,550 行降至约 2,950 行，不改变导航、表单语义、金额口径或审批状态机。
- 研究策略工作区拆出 Python 模板与输入校验模型、研究运行复核/因子发布、策略生命周期治理，主面板由约 3,690 行降至约 2,450 行；研究任务、复核和生命周期状态机保持不变。
- 交易 overview 增加显式 `workspace` 查询键，按七个子工作区裁剪明细载荷；共享组合/账户上下文、汇总和安全状态保持稳定，未传参数的旧客户端继续获得完整响应。
- Settings overview 的账户、会话、Broker 与系统状态查询装配迁入 application query；再平衡的目标组合、建议计算、换汇、调整、批准、拒绝、批量批准和订单草稿转换迁入 application command/use case，事务提交和 schema 投影不再留在 route。
- Data 新增按数据项、数据源和运行记录裁剪的单查询工作区投影；Review 通过范围与当前组合两个有界投影稳定首屏预算。Dashboard、Research、Trading、Data、Review 和 Settings 统一携带版本、缓存键、`as_of` 与局部 findings。
- 订单、绩效/复盘、公司行动和 `JobRun` 的 query/command/取消副作用迁入 application 用例；route 不再直接提交事务、执行 schema 投影或控制 Gateway/队列，架构测试阻止职责回流。
- Data、Research、策略健康、Broker 和绩效 Celery task 全部改为调用 application 用例；Worker 不再直接导入 ORM model、领域 service 或提交事务，定时任务的失败保留、重试与日志语义保持不变。
- 集中式 OpenAPI/TypeScript 字段契约清单已扩展到 Dashboard、News、Research、Trading、Data、Review、Settings、Rebalance 和 Order 的 54 个核心对象；另新增全量 OpenAPI 路径、参数、请求体、响应、鉴权与 schema 规范化清单，并从同一 schema 自动生成约 100 KB TypeScript 类型，任一契约变化都会在 CI 形成可审查 diff。
- DataHub 排队、立即执行和 A 股 bootstrap 任务现以 `domain_run_id` 关联领域 `DataJob` 与通用 `JobRun`；成功、失败、进度、当前步骤、运行历史和排队取消进入统一控制面。数据工作台新增执行状态与取消入口，失败或取消任务沿用领域重试流程；公共任务列表不会暴露其他用户的私有执行记录。

验证结果：后端全量 Ruff、289 个 Python 源文件严格 Mypy、862 项 pytest 通过，1 项可选 Qlib smoke 跳过；前端 53 个测试文件 / 369 项用例、ESLint、TypeScript 和 Next.js production build 通过；`git diff --check` 通过。2026-07-23 使用临时 development 账号完成 Chrome 真实图形化验收：排队任务显示 `0% / 0/1` 执行证据，取消后立即切换为“已取消”和重试入口，刷新后状态保持；`1280×900` 与 `390px` 视口分别满足 `scrollWidth = clientWidth`。验收发现并修复 4 个筛选控件缺少稳定 `name` 的问题，复验 Chrome Issues 为 0、控制台无应用错误；临时账号、会话、审计、`DataJob` 与 `JobRun` 已全部清理。

## 2026-07-21：真实交易供应商范围收敛为 QMT 与 PTrade

- 真实交易供应商白名单仅保留 QMT（miniQMT）和 PTrade；IBKR、富途及其它 Gateway 不再进入 production 发布、部署、影子运行或 L2 准入范围。
- 现存 IBKR connector、broker 换汇、环境变量和 profile 统一标记为待清理遗留实现，不再作为可用能力或兼容承诺。QMT 与 PTrade connector 尚未完成，真实交易继续关闭，后续必须分别完成受控 Windows agent、账户白名单、完整对账、20 个正式交易日影子运行和 L2 人工确认。
- IBKR Flex 与富途 OpenD 文件 adapter 仅保留受审离线历史事实迁移，不提供实时账户同步、订单提交或成交回报；新增统一接入边界、停用说明，并同步更新产品边界、系统架构、部署、发布验证、API、配置、路线图和状态文档。

验证结果：完成当前文档口径检索、相对链接检查和 `git diff --check`；本次范围只修改文档，未改动代码、配置或运行时行为。

## 2026-07-21：归档 PDF 进入版本化正文提取与基础检索

- 新增 `SourceDocumentExtraction` 与迁移 `20260721_0084`，按归档版本和 `parser_code / parser_version` 幂等保存解析状态、页数、字符数、正文哈希、截断及 OCR 需求；解析器升级会创建新版本，不覆盖旧提取证据。
- Data Worker 在归档后自动排队并消费正文提取任务。`pypdf` 在无应用 secret 的受限子进程中运行，受执行时限、内存、输出、页数和字符数约束；损坏、加密和超限文件失败关闭，纯扫描件显式标记 `requires_ocr`，不会伪装为已获得正文。
- 新闻 API 增加 `q` 条件，按既有市场、标的和事件过滤后最多扫描 500 条候选，并在标题、摘要和当前解析版本正文中执行大小写无关包含匹配；研究事件工作区提供检索、正文摘录和提取状态。该能力是有界基础检索，不替代搜索索引，也不包含 OCR、语义检索或 HTML 解析。

验证结果：后端 792 项用例中 791 项通过、1 项可选 Qlib smoke 跳过，274 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 366 项用例、ESLint、TypeScript 和 Next.js production build 通过；实际渲染 PDF 样本的可见文本与受限子进程提取结果一致，空白无文本层 PDF 正确标记 `requires_ocr`；四环境 Compose 配置测试与 diff whitespace 检查通过。development Chrome 真实验收覆盖桌面与 `390×844`：已确认三种正文提取状态、单字符检索禁用、Enter 提交、空结果恢复入口，以及 `600000.SS` 正文唯一命中和摘录展示。后续优化为“事件影响范围”表格增加 720px 最小宽度和局部滚动，为研究上下文及正文检索字段补齐稳定 `id/name`；复验确认页面 `scrollWidth = clientWidth = 390`、表格 `scrollWidth / clientWidth = 720 / 316`、长标题保持横向可读，Chrome Issues 为 0，刷新后控制台无应用级错误。临时公告、任务、账号和验收脚本均已清理。

## 2026-07-21：研究公告 PDF 进入独立归档任务平面

- 新增 `SourceDocumentArchive` 与迁移 `20260721_0083`，按不可变 DataHub evidence record 保存归档版本、任务、状态、对象引用、SHA-256、大小、抓取时间、尝试次数和失败恢复时间；研究投影更新不会覆盖旧证据版本。
- 新增默认关闭的 Data Worker 任务与 5 分钟 Scheduler 路由。外部抓取限制精确小写主机白名单、标准 HTTPS、无凭证 URL、公网 DNS、最多 3 次逐跳重校验的重定向、`application/pdf`、PDF 文件头和有界流式读取；成功对象写入既有本地/S3 存储，失败按配置重试并在 `DataJob` 保留任务证据。
- 新闻 API 增加当前证据版本的归档状态与完整性元数据，不暴露对象 key；研究事件和证券详情明确区分“仅外部原文 / 原文归档中 / 原文已归档 / 原文归档失败”。Compose 仅向 Data Worker 注入对象存储凭证，Scheduler 不持有该 secret。

验证结果：后端 784 项用例中 783 项通过、1 项可选 Qlib smoke 跳过，272 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 366 项用例、ESLint、TypeScript 和 Next.js production build 通过；四环境 Compose 配置测试与 diff whitespace 检查通过。Chrome 图形化验收因本机锁屏未执行，需解锁后补验两处归档状态标签及响应式布局。

## 2026-07-21：宏观与资金流进入研究 point-in-time 证据面

- 新增认证只读 `GET /api/v1/research/data-context`：按显式 `as_of` 有界读取宏观和资金流 `DataItemRecord`，宏观按 provider+指标、资金流按 provider+范围+标的保持独立。
- 选择规则先比较业务期间，再比较同期间 `known_at / ingested_at` 修订，避免旧月份晚修订覆盖更新月份；响应保留 record ID、有界原始标量 values、来源哈希、可见版本数及开放质量问题，不跨异构 provider 自动合并或生成结论。单条证据限制 20 个标量字段和 1,000 字符文本，并显式返回截断标识。
- 研究新增“数据证据”工作区，进入时才按当前标的加载第二个请求，展示宏观、资金流、修订和恢复入口；组件继续复用 shadcn/ui，并由 OpenAPI/TypeScript 契约、薄 route 和请求边界测试保护。

验证结果：后端 774 项用例中 773 项通过、1 项可选 Qlib smoke 跳过，270 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 366 项用例、ESLint、TypeScript 和 Next.js production build 通过。Chrome 图形化验收因本机锁屏未执行，需解锁后补验“数据证据”工作区的桌面/窄屏布局、标的切换、空态和质量提示。

## 2026-07-20：DataHub 公告与新闻进入研究证据链

- TuShare/AKShare 的公告与新闻原始任务在保存三时态 `DataItemRecord` 后，自动调用独立 application 用例，幂等形成 `SourceDocument`、`NewsArticle` 和证券关联；DataHub 继续拥有原始事实，Research 只保存可追溯投影。
- 研究文档证据保存 DataHub record ID、data item、provider lineage、来源哈希、`known_at`、`ingested_at`、规范化内容摘要和 HTTPS 原文入口。重复同步更新既有研究文档，不制造重复事件；历史 CSV 文档保持兼容并返回空证据字段。
- 研究事件雷达和证券详情新增 DataHub 证据标识及原文入口；OpenAPI/TypeScript 字段契约、应用边界、幂等更新、证券关联和旧数据兼容均由自动化测试保护。

验证结果：后端 769 项用例中 768 项通过、1 项可选 Qlib smoke 跳过，268 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。Chrome 图形化验收因本机锁屏未执行，需解锁后补验研究事件和证券详情的证据标识、原文新窗口及响应式布局。

## 2026-07-20：DataHub source selection 与概览输入边界收敛

- 新增 Data Source application use case，统一承接数据维度主备源选择、优先级重排、旧源禁用、provider 注册和返回装配；不支持维度的数据源继续返回相同 400 语义。
- 新增具名 `DataHubOverviewInputs`，将 overview 与 dimensions 共用的 provider、健康状态、source selection、任务和开放质量问题查询移出 route；较大的状态投影暂不在本轮改写。
- 新增主备源重排行为测试；架构守卫扩展到 source selection、overview 和 dimensions，共保护 17 个已迁移 DataHub route 不直接查询、提交或刷新数据库。

验证结果：后端 766 项用例中 765 项通过、1 项可选 Qlib smoke 跳过，267 个 Python 源文件严格 Mypy 与全量 Ruff 通过。本轮未修改前端界面或交互，未重复执行前端和图形化验收。

## 2026-07-20：DataHub provider 管理应用边界收敛

- 新增 Data Provider application use case，统一承接受支持数据源列表、配置创建与更新、单个及批量健康检查的查询和事务。
- provider 配置白名单、已有 secret 保留、响应脱敏、运行状态与下一动作判定一并迁出 route；内置 catalog 作为显式依赖注入，健康检查适配器继续可替换。
- provider 的 4 个 route 只保留鉴权、参数、目录注入和 404 映射；DataHub 架构守卫现已覆盖 14 个已迁移 route，防止 ORM 查询和事务职责回流。

验证结果：后端 765 项用例中 764 项通过、1 项可选 Qlib smoke 跳过，265 个 Python 源文件严格 Mypy 与全量 Ruff 通过。本轮未修改前端界面或交互，未重复执行前端和图形化验收。

## 2026-07-20：DataHub 任务与正式导入应用边界收敛

- 新增 Data Job application query，统一承接任务资源列表筛选和工作台分页、搜索、过滤范围汇总；route 不再直接构造任务 SQL 或汇总表达式。
- 新增 Data Import application use case，统一承接 GICS 与 ETF 正式导入的事务、read model 装配和列表查询；权限与 HTTP 错误映射继续保留在协议层。
- 架构守卫扩展到 10 个已迁移 DataHub route，禁止其重新执行 ORM 查询、提交或刷新；新增任务资源筛选行为测试，既有 GICS 幂等、拒绝批次和 ETF 穿透测试继续覆盖迁移后的完整契约。

验证结果：后端 765 项用例中 764 项通过、1 项可选 Qlib smoke 跳过，264 个 Python 源文件严格 Mypy 与全量 Ruff 通过。本轮未修改前端界面或交互，未重复执行前端和图形化验收。

## 2026-07-20：前端领域 client 全面收敛

- 将订单与交易概览、再平衡、FX 换汇、风险快照、组合优化和公司行动分别迁入 Trading、Rebalance、FX Conversion、Risk、Optimization 与 Corporate Action client，组合初始化和券商对账沿用各自领域入口。
- Trading 与 Market 生产组件完成直接领域导入；健康检查和公开行情迁入 Platform client。当前所有生产 feature 均不再依赖统一 `api-client.ts`。
- 统一 `api-client.ts` 从约 2,300 行降至约 180 行纯 re-export，不再保存请求实现。新增 Trading 与全局 feature 架构守卫，禁止任何生产功能重新依赖兼容 facade。

验证结果：后端 764 项用例中 763 项通过、1 项可选 Qlib smoke 跳过，262 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。本轮没有视觉或交互变化，未重复执行图形化验收。

## 2026-07-20：Settings 与 Auth 前端能力边界收敛

- Settings 工作区改为按事实所有者直接使用 Settings、Auth、Portfolio、Market Data、Broker、Broker Statement、Corporate Action 与 Research client，不再形成新的 Settings 大 client。
- Auth 生产组件完整迁入 Auth client；券商凭证、影子证据、实盘准入、历史账单、FX 和组合账户实现分别迁入对应领域模块。
- 统一 `api-client.ts` 删除上述重复实现并保留兼容 re-export；新增 Settings 与 Auth 架构守卫，禁止生产代码重新依赖统一入口。

验证结果：后端 762 项用例中 761 项通过、1 项可选 Qlib smoke 跳过，262 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。本轮没有视觉或交互变化，未重复执行图形化验收。

## 2026-07-20：Review 前端能力边界收敛

- 将日常记录、交易复盘、错误沉淀、复盘概览、绩效日序列与分析、绩效重建、账本快照和月度总结迁入 `lib/api/review.ts`。
- 新增轻量 Portfolio 和 Trading 领域查询入口，复盘工作区分别读取组合列表与成交列表，不把跨域事实错误归入 Review 模块。
- Review 工作区不再依赖统一 `api-client.ts`；旧入口删除重复实现并保留 re-export，架构测试禁止复盘生产代码依赖回流。

验证结果：后端 760 项用例中 759 项通过、1 项可选 Qlib smoke 跳过，262 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。本轮没有视觉或交互变化，未重复执行图形化验收。

## 2026-07-20：Data 前端能力边界收敛

- 将数据概览、数据维度、provider 配置与健康检查、A 股启动引导、同步任务、质量问题、通用记录、GICS 分类和 ETF 持仓受控导入统一迁入 `lib/api/data.ts`。
- Data 工作区的 5 个生产组件改为直接依赖 Data 领域 client；统一 `api-client.ts` 删除重复实现并以 re-export 保持既有调用兼容。
- 新增 Data 工作区架构守卫，禁止生产代码重新导入统一 client；兼容入口测试同步约束概览、provider、质量问题和任务能力只从领域模块转发。

验证结果：后端 759 项用例中 758 项通过、1 项可选 Qlib smoke 跳过，262 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。本轮没有视觉或交互变化，未重复执行图形化验收。

## 2026-07-20：Research 前端能力边界收敛

- 将研究、策略版本、回测、研究任务、研究制品、自选股写操作迁入 `lib/api/research.ts`，将市场与证券查询迁入 `lib/api/market.ts`，将研究触发的数据任务入口迁入 `lib/api/data.ts`。
- Research 工作区和异步研究 hook 改为直接依赖领域 client，不再通过统一 `api-client.ts` 获取能力；旧入口对迁移函数保留 re-export，现有调用方和 HTTP 契约无需同步迁移。
- 新增架构依赖守卫，禁止 Research 生产代码重新导入统一 client，并断言迁移后的统一入口只做领域兼容转发。

验证结果：后端 758 项用例中 757 项通过、1 项可选 Qlib smoke 跳过，262 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。本轮没有视觉或交互变化，未重复执行图形化验收。

## 2026-07-20：研究中心有界投影与策略可见性收敛

- 新增 `GET /api/v1/research/overview` 和应用层查询装配器，在同一 `as_of` 下返回市场、8 个候选标的、当前用户观察清单、8 条事件、策略、8 条活跃信号、5 条策略运行、5 条回测和局部 `findings`。
- `highlighted_signal_id` 可把分页窗口外的深链目标信号去重补入首位；市场规则、标的画像、关联事件和信号继续在用户选择上下文后按需读取，聚合接口不膨胀为详情全集。
- 研究中心首屏由最多 9 次资源请求收敛为一次领域请求；保留资源 API 供详情、写后刷新和兼容调用。新增独立 Research client 与 OpenAPI/TypeScript 字段契约测试。
- 将策略、版本、信号、运行和回测的读模型映射从 route 下沉到共享 projection；新增薄 route、应用层禁止依赖 HTTP、前端初始请求预算等架构守卫。
- 信号和策略运行补齐当前用户私有策略隔离，并保留系统内置策略可见；普通列表、精确信号 ID 和研究 overview 使用相同授权口径，跨用户深链不能读取私有研究事实。

验证结果：后端 756 项用例中 755 项通过、1 项可选 Qlib smoke 跳过，262 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。研究概览测试同时断言不预取市场详情、标的画像、关联事件或信号，专业工作区只在实际需要时读取对应详情。

## 2026-07-20：今日总览权威投影与首组架构边界落地

- 新增 `GET /api/v1/dashboard/overview` 和后端应用层投影，一次装配按首页裁剪的数据、研究、交易、复盘、设置摘要，由服务端统一生成六阶段工作流、当前步骤、证据、优先队列、恢复动作、结论和 `as_of`；不向首页传输订单、成交、券商连接等未使用明细。
- 今日总览改为只读取该投影；删除前端跨域优先级和工作流状态机，保留纯字段映射与展示。加载失败明确显示投影不可用并从同一端点重试，不再把局部空响应解释为业务完成。
- 将券商状态和系统状态装配从多个 route/service 副本收敛到共享服务；交易、设置、券商与系统端点复用同一事实读取。
- DataHub 首组质量问题、通用记录和血缘查询下沉到应用层，保留 `/api/v1/data/*` URL、schema 和错误语义；route 只负责鉴权、参数和 HTTP 错误映射。
- 新增架构依赖守卫和 Dashboard OpenAPI/TypeScript 字段契约测试，阻止首页重新依赖统一 client 或浏览器端业务状态机，并限制已迁移 route 回流 ORM 查询。

验证结果：后端全量 749 项通过、1 项可选 Qlib smoke 跳过，257 个 Python 源文件严格 Mypy 与全量 Ruff 通过；前端 53 个测试文件 / 365 项用例、ESLint、TypeScript 和 Next.js production build 通过。Chrome development 空账本/质量阻断状态已验证权威当前步骤、六阶段证据、优先队列、刷新与恢复入口，临时验收账号和会话已清理。

## 2026-07-20：建立系统功能架构与前后端收敛基线

- 基于 Next.js 工作区、typed client、FastAPI route、service、model 和 Worker 的逐层核验，形成[当前前后端功能架构评估](function-architecture-assessment.md)，明确现有用户入口、领域覆盖、查询装配、责任聚集点和契约治理缺口。
- 新增[系统功能架构](../../../overview/system-function-architecture.md)，把长期功能体系统一为一个决策入口、五个专业工作区、七个业务能力域和三个平台能力，并明确功能归属、事实所有者、主价值链、前后端职责和架构验收规则。
- 路线图新增 F1-F3 横向收敛计划：先完成无行为边界拆分，再建立权威决策投影和工作区 read model，最后推进核心用例、OpenAPI 契约和全域任务体验治理。该计划保持模块化单体，不引入独立 BFF 或提前微服务化。
- 根 README、文档中心、总览导航和项目导航已增加入口；相对链接、Markdown 表格、尾随空格、Unicode 破折号和 `git diff --check` 均通过。本次仅调整文档，不涉及运行时代码和图形化测试。

## 2026-07-20：权威证券代码变更生命周期

- 新增迁移 `20260720_0082` 和 `InstrumentLifecycleEventApplication`，把权威代码变更拆为不可变来源事件与 `scheduled / blocked / applied` 应用状态，保存输入哈希、尝试次数、阻断原因、受影响当前持仓、失效订单计划和新 ticker identifier 证据。
- 管理员 API 要求新旧代码、生效日、权威机构、唯一文件编号、HTTPS 原文、带时区发布时间和显式确认。完全相同来源幂等；文件复用、同日重复事件、身份/有效期冲突和来源哈希改写失败关闭。
- 应用保持永久 `instrument_id`，关闭所有旧 ticker 主标识并建立新有效期，同步当前持仓；没有执行订单的未提交计划因行情/风控证据过期而拒绝，历史订单、成交和已提交计划保持当时代码快照。
- 待提交、已提交、部分成交和撤单中的订单硬阻断代码切换，创建关键质量问题并每日重试；只有券商终态后才能应用。Data Worker 工作日 06:35 自动处理，日终绩效任务提供兜底。
- `corporate-action-state-v2` 新增当前/目标证券的身份事件状态，权威公告在生效前即使旧风险快照和再平衡建议失效。API、权限/幂等、计划失效、持仓同步、活动订单阻断/恢复、迁移往返和调度测试已补齐。
- 证券详情为管理员新增基于现有 shadcn/ui 的登记对话框、身份事件状态表和受控重试入口；表单明确展示活动订单硬阻断和历史快照边界，成功应用后自动进入新代码路由。
- 本轮通过全量 Ruff、250 个 Python 源文件严格 Mypy、后端全量测试（1 项可选 Qlib smoke 跳过）、前端 55 个测试文件 / 388 项用例、ESLint、TypeScript、Next.js production build 与 `git diff --check`。development PostgreSQL 已升级到 `0082`；Chrome 真实验收覆盖桌面和 `390×844`，确认当日应用后的路由切换、永久身份不变、两段 ticker 有效期、应用证据、管理员/只读角色边界、弹窗纵向滚动和零页面横向溢出，控制台无应用错误，临时用户与证券数据已清理。

## 2026-07-20：现金替代与结算后公告修订绩效回归

- 新增券商零股现金替代端到端绩效回归：券商实际现金进入非外部本金现金流水和 `broker_cash_settlement` 一次，未到账零股不进入持仓；当日权益增量、逐证券净损益和事件血缘严格对账。
- 新增已结算公告修订回归：相同 provider/event 的新来源哈希不会创建第二份权益或重复修改现金/持仓；原权益转 `reconciliation_required` 并生成 `CORPORATE_ACTION_REVISION_AFTER_SETTLEMENT`，重建绩效继续使用原事件 ID 和原结果。
- 该切片验证了现有不可变账本设计，不新增推断或自动覆盖逻辑；公司行动运行手册与路线图验收项同步更新。

## 2026-07-20：公司行动证据进入风险快照与再平衡竞态门禁

- 新增 `corporate-action-state-v1` 冻结器，按组合、账户集合和目标日稳定保存公司行动 ID、权益输入哈希/状态、已应用账本事件 ID、FIFO 批次分配 ID、券商结算审查状态、待处理和人工核对权益，并生成确定性状态哈希。
- `RiskSnapshot.data_lineage` 把该状态纳入不可变输入哈希；仅新增应收、账本事件或券商结算而现金/持仓暂未变化时，也会形成新的风险输入版本。
- 再平衡建议复制同一公司行动状态，在计算阶段比较目标专属风险快照；批准和转单阶段重新查询当前事实。任何差异均失败关闭并要求重新生成风险快照和建议，不能通过人工说明绕过。
- 新增风险 API 血缘断言、再平衡冻结断言和“建议形成后新增公司行动事件必须拒绝批准”回归测试；领域模型、API 参考、运行验收和路线图已同步。
- 本轮后端全量测试通过（1 项可选 Qlib smoke 跳过），248 个 Python 源文件严格 Mypy、全量 Ruff 与 `git diff --check` 通过。

## 2026-07-20：权威条款驱动的证券终止现金结算

- 新增 `terminal_cash_settlement` 公司行动与迁移 `20260720_0081`。权威条款登记要求 `admin` / `trader`、永久证券身份、发布机构、文件编号、HTTPS 原文、带时区发布时间、登记/生效/结算日、币种和税前/税后每股现金；相同来源版本幂等，缺证据或日期/币种矛盾失败关闭。
- simulated 账户只在当前持仓、可用数量和全部 FIFO 批次仍与登记日完全一致时全量注销证券并入账。批次保留原始数量/单位成本历史，新增释放成本、现金处置价款和批次实现盈亏；证券处置款使用独立非外部本金现金类型，重放不会重复影响余额。
- paper/券商账户仍只记录预期，实际负股份和现金由原始账单核销，终止结算禁用零股现金替代宽容。日终账本升级为 `portfolio-ledger-eod-v3`，会保留当日公司行动关闭批次；绩效升级为 `close-to-close-lot-ledger-v7`，可在终止日无行情时使用终止前最后官方收盘价，并冻结公司行动事件与批次分配 ID。
- 交易持仓页新增基于现有 shadcn/ui 的权威条款登记对话框、显式不可逆提示、原文链接和登记后组合处理；API、typed client、权限、幂等、守恒、券商匹配、迁移往返、绩效与组件测试已补齐。运行边界见[公司行动与复权运行手册](../../../operations/corporate-actions.md)。
- 前端通过 54 个测试文件 / 385 项用例、ESLint、TypeScript 和 Next.js production build。Chrome 真实验收覆盖桌面与 `390×844`：权威证据表单、HTTPS 失败关闭提示、长表单底部操作区和纵向滚动均可用，窄屏 `scrollWidth = clientWidth`，控制台无应用错误；临时账号与账本已清理。隔离容器 `verify` 仍被本机 Docker Desktop Keychain `-25293` 的公共镜像凭据故障阻断，本机等价门禁与 Compose/CLI 配置测试均已通过。

## 2026-07-20：A 股证券生命周期与退市边界

- TuShare `stock_basic` 从只抓在市证券升级为分别抓取 `L`、`D`、`P`、`G` 四类状态，并正式读取 `delist_date`。同一证券在同批次出现冲突状态时整批失败，避免按请求顺序静默覆盖。
- A 股主数据同步校验状态与日期组合：退市缺少日期、非退市携带退市日期、退市早于上市和未知状态全部失败关闭；普通同步不能把已退市证券重新标记为上市。
- A 股数据集持久化使用数据库保存点：任一记录失败会回滚该批全部业务事实，同时在外层保留失败 `DataJob` 和错误信息，避免“可排障”与“整批原子性”互相冲突。
- 退市继续沿用同一永久 `Instrument.id`，并把来源 ticker 的 `valid_to` 关闭到退市日、撤销当前主标识。过会后补上市日期会修正同一 identifier 的占位起点，代码变更后退市会关闭当前代码而不生成重叠版本；退市日历史查询仍可解析，次日起代码失效。证券详情和研究画像补齐“已过会/待上市”中文状态。
- Data Scheduler 新增工作日 06:30 的证券主数据刷新，可由 `INSTRUMENT_MASTER_AUTO_SYNC_ENABLED` 控制；四环境示例和 Compose worker/scheduler 均已接线。
- 主数据退市不推断最后成交价、不自动卖出、不删除持仓，也不伪造账户现金。退市账户终止结算继续要求权威条款或券商实际记录，并沿用公司行动账本与对账安全门。当前运行和恢复边界见[数据平台运行手册](../../../operations/data-platform.md)。
- development 真实 Chrome 已验证证券详情展示“已过会/待上市”、永久身份和代码有效期；`390×844` 窄屏下 `scrollWidth = clientWidth = 390`，关键状态均可见且无浏览器 warning/error。临时证券与验收脚本已清理。

## 2026-07-20：富途 OpenD 纯现金股息原生导入

- 新增 `futu-opend-cash-flow-v1` 受限 adapter，严格读取官方 `get_acc_cash_flow` DataFrame CSV 的 `cashflow_id`、清算/交收日、币种、类型、方向、金额和备注字段；原始正文不持久化，批次冻结逐字 SHA-256、所选源行和 adapter 版本。
- 设置页采用两阶段工作流：先预览原始流水，再由用户把每个 cashflow ID 显式标记为税前股息、预扣税或忽略。系统不解析 `cashflow_type` / `cashflow_remark` 猜证券或税务语义，证券身份来自用户明确选择的唯一待券商结算 entitlement。
- 所选税前股息必须为正向 `IN`，预扣税必须为负向 `OUT`，且全部同币种、同交收日。只有净额、模拟账户、送股/拆并股、重复 ID 和账户/权益不一致均失败关闭；富途官方返回不携带 `acc_id`，因此调用 OpenD 时使用的账户 ID 作为显式请求上下文证据保存。
- 新增预览/导入 API、typed client、官方字段 fixture、解析失败、角色选择、幂等应用和实际结算集成测试；运行方式和恢复边界见[富途 OpenD 现金股息导入](../../../operations/futu-opend-cash-dividends.md)。
- development 真实 Chrome 已完成桌面与 `390×844` 窄屏闭环：绑定冻结权益、读取三条流水、显式选择税前股息与预扣税、生成净额 80 USD 的结算证据并应用，当前账户现金保持 10,000 USD。验收发现并修复长表单超出视口后角色操作会关闭 Dialog 的问题，导入框现为有界滚动容器，角色改用同行单选按钮；窄屏 `scrollWidth = clientWidth = 390`，浏览器无应用 warning/error，临时数据和临时角色均已清理。
- 修复长时间保持工作台打开时 access token 到期后的首次操作失败：前端按 JWT `exp` 提前一分钟轮换 refresh token，并在窗口重新聚焦或恢复可见时复核到期状态；刷新失败采用固定间隔重试，不用延长 access token 生命周期规避问题。

## 2026-07-20：IBKR Flex 公司行动原生导入

- 新增 `ibkr-flex-corporate-actions-v1` 受限 adapter 和专用 API，解析官方 Activity Flex XML/分段 CSV 的 Corporate Actions 与 Cash Transactions。适配器要求单账户和 `ActionID`，以正式关联键聚合股息、预扣税、股份与现金结算；不读取 `Description` 猜测事件。
- 支持 `CD`、`SD`、`CS`、`FS`、`FI`、`RS` 和 `CA`。Dividends 正数金额作为税前股息，Withholding Tax 负数金额单列为税，净现金由两者相减；合并、代码变更、退市等未建模类型失败关闭。
- 原始文件正文不持久化；批次冻结原文 SHA-256、格式、账户、市场、行数、ActionID、transaction/trade ID、conid、完整受限源行和 adapter 版本。通用 CSV 端点不能自行声明 IBKR 来源，相同原文件重放只形成一个批次。
- 设置页新增标准 CSV、IBKR Flex XML 和 IBKR Flex 分段 CSV 三种明确路径，以及市场、paper/live/历史环境、账户严格核对和原始证据说明。解析后继续复用既有公司行动实际结算、人工审查和完整账户对账安全门。
- 新增 XML/CSV 等价样例、金额口径、缺失 ActionID、危险 XML、不支持类型、账户不一致、幂等、权限和实际结算集成测试；运行方式见[IBKR Flex 公司行动导入](../../../operations/ibkr-flex-corporate-actions.md)。

## 2026-07-20：券商公司行动实际结算闭环

- 新增迁移 `20260720_0080` 和不可变 `CorporateActionBrokerSettlement`。每笔事实冻结券商 transaction ID、账单/源行哈希、实际税前现金、预扣税、现金替代、股份变化、匹配依据和逐字段差异；同一券商事件、源行或 entitlement 不能重复结算。
- 券商账单契约升级为 `broker-statement-import-v2`，支持独立 `corporate_action` 文件，不要求重复导入或覆盖已经存在的日终快照。匹配优先使用显式 entitlement ID，其次按账户、永久证券身份、金额/股份和计划日期唯一选择；多候选失败关闭。
- 券商零股结果允许以“实际整股 + 小于一股的现金替代”无差异结算；系统不推断现金替代价格。预期税前/税额/税后现金或股份超容差时保存实际事实并启用全环境 `reconciliation_block`。
- 交易持仓工作区同时展示预期与券商实际现金、税额、现金替代和股份，支持乐观版本的“接受实际结果 / 等待券商更正”。接受实际值不会绕过完整账户对账；安全门只能由后续完整对账恢复。
- 日度绩效识别券商实际现金/股份事件，股息和现金替代继续归入证券损益而非外部本金。迁移往返、通用导入、差异阻断、人工接受、零股现金替代、typed client 和组件测试已补齐。

## 2026-07-20：公司行动账户账本与显式复权口径

- 新增迁移 `20260720_0079`，以不可变 `CorporateActionEntitlement`、`CorporateActionLedgerEvent` 和 `CorporateActionLotAllocation` 冻结账户登记日权益、应收/派付事件及 FIFO 批次数量分配。相同事件重放幂等，已结算公告修订、缺登记日快照和持仓批次变化均失败关闭。
- simulated 账户按实际处理日写股息现金流水并调整送转/整股并股数量；税前、估算税额和税后金额分别保留，批次总成本基础守恒。A 股/港股非整股结果等待现金替代；paper/真实券商账户只生成 `awaiting_broker` 预期，不提前修改真实余额。
- 标准事件回测固定 `raw` 成交价格，并按当时已知公告处理应收现金、派付和整股数量变化。日度绩效升级为 `close-to-close-lot-ledger-v6`，公司行动现金归入证券收益而非外部本金，证券交付反推期初数量并沿 FIFO 来源归因。
- 新增统一 `explicit-raw-qfq-hfq-v1` 转换和 `/market-data/adjusted-bars`：`qfq` 以查询区间末日因子锚定，`hfq` 使用累计因子，响应保留原始价、因子 record/provider/known_at 和政策；复权因子缺口整体返回 409。风险、因子和 Brinson 消费者复用同一转换语义。
- 交易持仓工作区新增公司行动权益表、状态标签和人工核对告警；高优先级异常进入交易待办并直达持仓。新增 typed client、API/账本/回测/迁移/组件测试和[公司行动与复权运行手册](../../../operations/corporate-actions.md)。

## 2026-07-20：IBKR 真实换汇与 settled cash 对账

- 新增迁移 `20260720_0078`、`FxConversionSubmission` 和不可变 `FxConversionBrokerEvent`。同一 IBKR external account 可映射同一组合中的多个币种子账户；计划和执行显式区分 `simulated` / `broker`，提交冻结请求哈希、稳定 client order ID、资金预占、券商状态、ledger 基线和逐次事件。
- IBKR Client Portal connector 增加固定 schema 的 currency conversion 提交、当前 reply ID 人工确认和状态查询。adapter 在提交前核对双币种 `settledcash`，通过官方 currency pair/conid 发送 `MKT BUY + isCcyConv + fxQty + cOID`，只接受订单引用和货币对匹配的 CASH 成交；API 不持有 connector token。
- 独立 Broker Worker 处理提交结果未知、券商警告、成交和延迟结算。券商接受订单不会修改现金；只有 CASH 成交、来源/目标 settled cash 差额和内部基线同时通过 `ibkr-fx-settled-cash-v1` 对账，才释放预占并写 `fx_debit` / `fx_credit`。不一致会保留预占并启用 `reconciliation_block`。
- 再平衡工作台复用现有 shadcn/ui 组件展示模拟/券商执行模式、预占金额、提交状态、IBKR 警告显式确认和人工对账阻断。两种模式结算后都要求重新计算建议，旧建议不会直接转成证券订单。
- 新增[真实换汇运行手册](../broker-and-automation/broker-fx-conversions.md)，记录多币种账户建模、Gateway/session、状态处置、故障恢复和真实 paper/live 演练边界。自动测试只验证官方契约和故障状态机；仓库没有 IBKR 用户凭证，未把真实 Gateway 成交宣称为已验收。
- development PostgreSQL 已无损升级到 `0078`，Broker Worker 已注册换汇任务，Broker Scheduler 每 15 秒触发一次待处理扫描。当前源码通过 685 项 API 全量测试（1 项可选 Qlib smoke 因未安装 extra 跳过）、238 个 Python 源文件严格 Mypy 和全量 Ruff；前端通过 51 个测试文件 / 375 项用例、ESLint、TypeScript 和 Next.js production build，CLI、Compose 配置、服务健康检查与 `git diff --check` 均通过。Chrome 图形验收覆盖 1440×900 与 390×844，人工确认、模拟/真实环境标识和资金预占均可读，两种视口无页面级横向溢出，控制台无 warning/error；验收数据和临时脚本已清理。尚未使用真实 IBKR Gateway 凭证执行 paper/live 成交，因此该外部联调仍按运行手册列为上线前门禁。

## 2026-07-20：ETF 正式持仓与 PCF 证据链

- 新增迁移 `20260720_0077`，以不可变 `EtfHoldingSnapshot` 和逐成分 `EtfHoldingComponent` 分离发行人每日组合、基金定期报告与 PCF 申赎篮子；保存正式 HTTPS 来源、来源文档 ID、公开时间、文件哈希和操作审计，原始 CSV 不持久化。
- 新增 `official_etf_disclosure` DataHub provider、受控 CSV 导入 API 与工作台。证券/基金成分必须解析到永久证券身份，实际组合权重合计需处于 99.5% 至 100.5%，正权重股票身份覆盖需达到 99.5%；结构错误整批拒绝，质量不足的有效文件保留证据但不可用于穿透。
- ETF 行业暴露升级为 `etf-industry-lookthrough-v2`：七日内发行人每日实际组合优先，其次为不超过 45 天的正式指数代理，再以 130 日内基金定期报告作为最后依据。风险、目标、优化和归因沿用冻结证据；PCF 永远不进入实际组合穿透。
- 新增 API/时点穿透、PCF 不越权、迁移和前端导入工作流测试；专门参考文档记录 SEC Rule 6c-11、中国基金定期披露与上交所/深交所 PCF 的口径边界。
- development PostgreSQL 已无损升级到 `0077`。当前源码通过 676 项 API 全量测试（1 项可选 Qlib 原生 smoke 因本地未安装 extra 而跳过）、235 个 Python 源文件严格 Mypy 和全量 Ruff；前端通过 51 个测试文件 / 373 项用例、ESLint、TypeScript 和 Next.js production build，`git diff --check` 通过。Chrome 真实验收覆盖 1440px 与 390×844，正式披露归入公开数据源、PCF 边界和表单语义清晰，两种视口均无页面级横向溢出且控制台无应用错误；Chrome 当前文件选择能力不能注入本地二进制文件，因此导入提交由组件测试和 API 集成测试覆盖，未把未执行的浏览器上传记为通过。临时证券、分类、provider 健康记录和 CSV 均已清理。

## 2026-07-19：S&P Global GICS 正式授权分类接入

- 新增迁移 `20260719_0076`、`GicsClassificationImport` 批次证据和
  `InstrumentClassification` 的 `scheme_version`、`source_reference`、
  `source_record_id`。系统不内置或伪造专有公司分类，只接收使用者已获授权的 GICS Direct /
  History 交付。
- `sp_global_gics` provider 以授权参考和交付渠道建立本地就绪检查；`OK` 明确不表示已经登录或
  探测供应商网络。Provider catalog、数据项和数据维度新增
  `global_gics_classifications`，通用同步任务被禁用，统一引导到受控导入工作台。
- CSV 导入只接受永久证券 ID、ticker+market、ISIN、CUSIP、SEDOL 或 FIGI 的唯一解析，不做名称
  或模糊匹配。8 位代码展开为四级分类；History 要求逐行生效日期，同一证券区间不能重叠。
  任一异常整批拒绝，不产生部分分类；相同来源包、版本和文件哈希幂等复用。
- `valid_from/valid_to` 保存业务有效区间，实际收到时间保存为 `known_at`，晚到历史文件不会形成
  前视数据。原始 CSV 仅在请求事务中解析，数据库只保留 SHA-256、来源批次、质量 finding、
  标准化分类和审计日志。
- 数据源管理新增授权文件工作台：可配置数据包、版本、来源、数据包日期和收到时间，上传 CSV 并
  显式确认授权，随后查看最近批次的解析、写入/复用、拒绝和文件哈希证据。正式契约、运行和
  投资工作流已写入 [GICS 授权分类导入](../../../reference/gics-classification-import.md)。
- development PostgreSQL 已无损升级到 `0076`。当前源码通过 676 项 API 全量测试、233 个
  Python 源文件严格 Mypy 和全量 Ruff；前端通过 50 个测试文件 / 372 项用例、ESLint、
  TypeScript 和 Next.js production build，CLI、四环境 Compose 配置、UI 结构扫描与
  `git diff --check` 通过。Chrome 真实验收覆盖 1440×1100 桌面和 390×844 窄屏，均无页面级
  横向溢出，未配置授权时导入动作明确禁用且给出恢复路径，控制台无应用级 error。隔离 test
  image 重建仍被本机 Docker Keychain `-25293` 阻断，因此后端复用 development Linux
  依赖环境、显式 test 配置和 `/tmp` 制品根执行；未把失败的镜像重建记为通过。

## 2026-07-19：策略健康连续失败外部告警

- 新增迁移 `20260719_0075` 与不可变 `StrategyHealthAlertDelivery`。系统按不同计划日统计同一健康政策的连续失败，默认第二次失败创建唯一 `failure_threshold_reached` incident；后续同一失败周期不重复建 incident，首个成功批次创建 `recovered`。同日任务重试不会错误增加连续次数。
- 告警载荷只包含环境、批次 ID、政策、计划日、状态、连续次数和阈值，不外发原始异常、用户邮箱、策略源码或 findings。每条投递冻结规范 JSON、SHA-256、端点指纹、尝试次数、下一次重试、HTTP 状态和最终结果；请求以 event ID 幂等，并使用覆盖时间戳和原始 body 的 HMAC-SHA256 签名。
- Data Worker 在事件创建后即时尝试投递，Data Scheduler 每 5 分钟唤醒到期重试；非 2xx 和网络错误按 5 分钟起始指数退避，成功或耗尽重试写系统审计，告警故障不会覆盖原始健康扫描事实。API 和设置中心展示未启用、已就绪、等待重试、投递正常或耗尽失败状态，不返回 endpoint 或 secret。
- staging / production 默认保持关闭；启用时 CLI 和应用配置共同要求 HTTPS endpoint 与至少 32 位 secret，配置不完整会在部署前失败关闭。Compose 只向 API/Data Worker 透传告警配置，Data Scheduler 不持有 webhook secret；目标环境仍需从 secret manager 注入真实值并按运维手册完成 incident、去重、503 重试、recovery 和耗尽重试演练。
- development PostgreSQL 已无损升级到 `0075`。当前源码在全新 PostgreSQL / Redis 上通过 674 项 API 全量测试（包含真实 Qlib smoke）、231 个 Python 源文件严格 Mypy 和全量 Ruff；前端通过 49 个测试文件 / 371 项用例、ESLint、TypeScript 和 Next.js production build，CLI、四环境 Compose 配置与 `git diff --check` 通过。Chrome 真实验收覆盖 1440px 桌面与 390×844 窄屏，两种视口均无横向溢出且控制台无应用级 warning/error。

## 2026-07-19：Qlib 原生 DatasetH/Recorder 因子研究工作流

- 新增受控的 `microsoft_qlib_native_v0.9.7` 工作流。系统从不可变 `cn_a_daily_bars` 快照构造 9 个日频价量特征，经逐日 MAD 去极值和标准化后交给 Qlib `DataHandlerLP`、`DatasetH`、受控 `LinearModel` / `LGBModel`、`Recorder` 与 `SignalRecord`；训练、验证和测试区间显式隔离，并按实际交易日核验 purge，禁止 Qlib 自行访问外部 `provider_uri`。
- 预测结果会标准化为永久证券身份下的因子暴露，并进入统一研究运行、质量 finding、人工复核和不可变制品链。模型制品只保存 Ridge 参数或 LightGBM `dump_model` 的安全 JSON，不把 pickle 作为产品制品；系统重算下一交易日收益、IC / Rank IC 和横截面控制证据，Qlib 原生结果始终 `promotion_eligible=false`，不能直接晋级策略或生成订单。
- API 新增异步 Qlib workflow 任务类型和创建端点，Research Worker、恢复、取消、Gateway 路由与独立容器镜像均已接通。development 默认安装 `qlib-native` extra；staging / production 必须显式提供 `QLIB_SANDBOX_IMAGE`，部署配置与 CLI 测试会失败关闭，Qlib 任务不会复用普通 Python sandbox 镜像。
- 策略验证中心新增三段式“冻结数据 → 原生建模 → 系统验收”工作区，支持研究标的、模型、训练/验证/测试窗口、预测期限、交易日隔离和受控模型参数，并展示 Recorder 组件、预测与模型制品、质量 finding、IC 指标和不能直接晋级的边界。刷新页面后可恢复异步任务与结果，统一研究历史可识别 Qlib 运行。
- 当前源码在全新 PostgreSQL / Redis 上通过 669 项 API 全量测试（包含真实 pyqlib 0.9.7 `DatasetH`、模型训练、Recorder 与 `SignalRecord` smoke）、230 个 Python 源文件严格 Mypy 和全量 Ruff；前端通过 49 个测试文件 / 371 项用例、ESLint、TypeScript 和 Next.js production build，CLI、四环境 Compose 配置与 `git diff --check` 通过。Chrome 真实验收覆盖 1440px 桌面与 390×844 窄屏，两种视口均无页面级横向溢出，单标的错误被明确阻止，控制台无应用级 warning/error。Docker test image 重建在拉取 `python:3.12-slim` 元数据前仍被本机 Docker Desktop Keychain `-25293` 阻断，因此未把镜像重建记为通过。

## 2026-07-19：国家与点时基本面多组分类控制因子模型

- 因子收益模型升级为 `categorical-controlled-wls-next-session-v3`。同一横截面可同时加入行业、国家/地区、盈利能力和杠杆等任意数量分类组；每组独立选择参考类别并执行成交额加权零和约束，逐期冻结类别收益、参考类别、有效样本量、回归诊断和输入哈希。
- 分类组独立准入：要求全截面覆盖、同一体系、至少两个类别且每类至少两只证券。单一市场截面的国家组标记为 `not_applicable`；缺失、混合体系或稀疏证据标记为 `not_available` 并产生质量 finding，不会伪装为已控制，也不会迫使其他合格组退出模型。
- 正式国家证据来自 `Market.country_code` 的 ISO 3166-1 alpha-2 主数据。市场 CSV 导入新增可选 `country_code`，并只对 `CN`、`CN_A`、`HK`、`US` 提供受控兼容映射；迁移 `20260719_0074` 不从币种、证券名称或历史结果猜测其他市场。
- `cn_a_finance_basic` 标准化任务在保留旧读模型的同时写入不可变三时态 `DataItemRecord`。因子标签只读取启用的 primary provider、在载荷日已知且报告期不晚于载荷日的版本；ROE 按亏损/低/中/高固定分组，资产负债率按低/中/高固定分组，超过 550 天或字段缺失时失败关闭。
- `FactorModelRelease`、`RiskSnapshot`、API 和前端类型冻结每组状态与体系；持有期归因升级为 `carino-linked-factor-attribution-v2`，把国家/基本面类别贡献与风格因子、行业、截距、未解释项共同严格对账到 TWR。研究发布、目标风险和复盘工作台均可直接核验控制组状态和贡献。
- Qlib CSV/Parquet 受审转换器新增 `--control-config`，允许显式映射任意外部分类列和体系；证据保持 `external_review`，不能冒充系统主数据或绕过研究批准。
- development PostgreSQL 已升级到 `20260719_0074 (head)`。当前源码在隔离 PostgreSQL/Redis 上通过 660 项 API 全量测试、229 个源码文件 Mypy 和全量 Ruff 检查；前端通过 48 个测试文件/367 项用例、ESLint、TypeScript 和 production build。Chrome 真实验收覆盖研究与绩效页面，2545px 桌面和 390×844 窄屏均无页面级横向溢出，控制台无 warning/error；临时用户和隔离测试容器/网络已清理。

## 2026-07-19：申万行业数据与 ETF 指数代理穿透

- 新增迁移 `20260719_0073`，目标持仓以 `industry_exposures` 和 `industry_lookthrough` 冻结分数型行业暴露及完整来源证据。普通证券继续兼容正式 `InstrumentClassification`；申万成员关系可通过 `cn_sw_industry_membership` 按纳入/移出日期和 `known_at` 解析。
- 新增 `cn_etf_tracking_index` 正式数据项，只接受供应商明确提供的稳定 `index_code`，不会从基金名称或业绩基准文本猜测。ETF 以同 provider、截至目标日可知且不超过 45 天的 `cn_index_weights` 作为代理组合，再按成分证券的目标日正式一级行业分类计算穿透暴露。
- `etf-index-industry-lookthrough-v1` 要求成分行业权重覆盖至少 99.5%；跟踪指数、成分权重、分类或时效不满足时失败关闭。结果明确标注为“跟踪指数代理穿透”，不冒充基金实际持仓或每日 PCF 申赎清单。
- 目标暴露证据升级为 `target-exposure-gates-v3`，保存穿透方法、跟踪记录、指数权重、分类记录和覆盖率。PyPortfolioOpt 行业中性、风险预算行业上限及自定义行业约束改用逐资产分数型系数，ETF 不再被压成单一行业。
- 再平衡工作台可选择 TuShare 行业、申万或已接入正式数据的 GICS 体系；目标摘要与优化候选显示 ETF 跟踪指数、行业数量和主要穿透行业。
- development PostgreSQL 已升级到 `20260719_0073 (head)`。当前源码在 Linux 完整依赖环境和全新 PostgreSQL/Redis 上通过 659 项 API 测试、229 个源码文件 Mypy 与 Ruff；前端通过 48 个测试文件/367 项用例、TypeScript、ESLint 和 production build，CLI、四环境 Compose 配置与 `git diff --check` 通过。Chrome 真实验收可选择申万/GICS，桌面 2560px 无页面级横向溢出且控制台无 warning/error；临时账户、组合、会话和隔离测试容器/卷均已清理。

## 2026-07-19：双引擎前瞻情景风险与目标 ES 门禁

- 新增迁移 `20260719_0072` 和 `student-t-and-block-bootstrap-forward-scenarios-v1`。风险快照复用已经审查的 point-in-time 本位币收益矩阵、Ledoit–Wolf 年化协方差和当前/目标固定权重，分别生成 10,000 条方差校准 Student-t 厚尾路径与 10,000 条 5 日移动区块 Bootstrap 路径，默认期限为 20 个交易日。
- 两个引擎都使用零日漂移、现金日收益为 0 和固定权重每日再平衡，随机种子由价格、权重和模型参数确定，因此相同输入可精确重放。结果分别保存期限亏损及超过 5%/10% 的路径占比、收益分位、95%/99% VaR 与 ES、最大回撤分位和最差终值/最差回撤代表路径。
- 日常风险工作区展示两个引擎的并列结果和逐指标保守包络，不把路径占比包装成收益预测。Student-t 覆盖历史窗口未出现过的厚尾冲击，移动区块 Bootstrap 保留历史连续波动；当前实现是组合级风险，不提供逐证券模拟路径归因，也不覆盖盘中流动性、政策事件或真实税费。
- 目标 `ready` 快照的前瞻保守 ES 95% / 总权益会冻结到再平衡建议，并复用版本化 `RiskBudget.max_portfolio_stress_loss` 执行硬门禁。旧快照没有前瞻字段时保持兼容，不从正态或历史 VaR 反推模拟结果。
- development PostgreSQL 已无损升级到 `0072`。Chrome 真实展示 20,000 条路径的保守包络和双引擎对比，桌面与 390×844 页面无横向溢出，窄屏表格只在自身容器滚动，控制台无 warning/error，临时账户和快照已清理。
- 最终质量门已通过连接全新 PostgreSQL/Redis 的 654 项 API 全量测试、Ruff、228 个 Python 源文件严格 Mypy、48 个前端测试文件/367 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置和 `git diff --check`。隔离 test image 重建仍被本机 Docker Keychain `-25293` 阻断，因此复用 development Linux 依赖环境挂载当前源码执行，临时数据库、Redis 和容器已清理，未把镜像重建记为通过。

## 2026-07-19：Brinson-Fachler 主动收益归因

- 日度绩效升级为 `close-to-close-lot-ledger-v5`，逐证券证据新增期初/期末本位币市值，以及绩效日当时可知的 `TUSHARE_INDUSTRY` 一级分类 record、scheme 和来源哈希。旧日度记录继续可用于 TWR，但缺少正式分类或期初权重时不会生成伪精确 Brinson 结果。
- 区间分析升级为 `performance-review-v7`，新增 `brinson-fachler-carino-linked-v1`。模型读取投资政策的正式基准、TuShare `cn_index_weights` 不可变权重、同源日线与复权因子，逐日计算行业配置、选择和交互效应，再以 Carino 主动收益链接严格对账区间组合收益与基准收益之差。
- 指数权重按每个绩效日的知识截止时间选择当时版本，后续修订不回填历史；基准成分收益、复权因子和正式行业分类也执行逐日时点截止。基准权重/收益/分类覆盖或组合正式分类覆盖低于 99.5%、权重陈旧超过 45 天时，该日归入未解释主动收益并显式降级，不用当前数据补洞。
- 复盘工作台新增 Brinson 主动收益卡片，展示主动收益、配置/选择/交互/未解释项、交易日覆盖率和逐行业贡献，并提供投资政策、指数权重、行情与分类的恢复入口。金额归因、因子归因和 Brinson 归因保持三个独立口径。
- Chrome 真实验收使用 3 个绩效日和 2 个行业的正式证据链，页面显示 3/3 覆盖、主动收益 1.54%、选择效应 1.47%、交互效应 0.08% 且 residual 为 0；桌面与 390×844 均无页面级横向溢出，窄屏行业表在自身容器滚动，应用控制台无 warning/error，验收数据已清理。
- 最终质量门已通过连接全新 PostgreSQL/Redis 的 651 项 API 全量测试、Ruff、227 个 Python 源文件严格 Mypy、48 个前端测试文件/367 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置、UI 结构扫描和 `git diff --check`。Docker test image 重建仍被本机 Keychain `-25293` 阻断，因此后端复用 development Linux 依赖环境挂载当前源码执行，未把镜像重建记为通过；隔离服务与数据卷已清理。

## 2026-07-19：真实日内现金流 XIRR 与逐笔证据

- 新增迁移 `20260719_0071`，`CashMovement.occurred_at` 可保存真实发生时间。新的模拟账户入金、成交现金、换汇结算和历史成交会写入实际时间；历史账单的外部本金流可在 `traded_at` 提供带时区时间。旧流水保持 `null`，不以导入时间冒充发生时间。
- 区间分析升级为 `performance-review-v6`，新增 `xirr-intraday-cash-flow-v1`。模型以期初估值为投资者现金流出、外部入金为流出/出金为流入、期末估值为流入，按实际秒级间隔求年化 XIRR；同时复核底层非成交现金流水与日度绩效现金流一致，并保存估值边界、逐笔本位币金额、时间来源、冻结 FX 和 record ID。
- 求解器在 `log(1 + rate)` 空间扫描和二分，不依赖电子表格库；没有正负现金流、证据不完整或没有根时不返回结果，检测到多个数学根时明确返回 `multiple_solutions`，绝不按“更好看”选择一个。旧流水缺少时间时按账本日 12:00 估计并标记 `estimated`；外币流水使用当日冻结收盘 FX，也单独披露未使用盘中成交汇率。
- 复盘工作台在 Modified Dietz 兼容指标之外新增年化 XIRR、时间覆盖状态和最近 12 条现金流证据表。Chrome 真实验证一年区间与 10:18 精确入金，展示期初 -100,000、入金 -50,000、期末 165,000 和年化 XIRR 12.68%；390×844 页面无横向溢出，证据表在自身容器内滚动，控制台无 warning/error，临时账号和账本已清理。
- development PostgreSQL 已无损升级到 `0071`。最终质量门已通过隔离 test image 挂载当前源码与 Linux 依赖、连接全新 PostgreSQL/Redis 的 API 全量回归，Ruff、226 个 Python 源文件严格 Mypy、48 个前端测试文件/367 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置、UI 结构扫描和 `git diff --check`；隔离服务已清理。

## 2026-07-19：固定权重历史模拟与保守尾部风险门禁

- 新增迁移 `20260719_0070` 和 `fixed-weight-historical-simulation-95-v1`。风险快照在同一 point-in-time 复权、本位币共同价格矩阵上，分别以当前权重和目标权重重放历史日收益，输出经验 95% VaR / ES、最差日、偏度、超额峰度、当前权重历史最大回撤，以及最差 5 个场景的逐证券收益和损失贡献。
- 经验尾部按最差 `ceil(5% × 共同收益观测数)` 个真实观测计算，不对收益分布作正态假设；每个组合路径采用固定目标权重日频再平衡，现金日收益按 0 处理。结果用于比较历史冲击下当前与目标组合，不冒充未来事件预测、盘中路径、蒙特卡洛压力测试或极端损失上限。
- 再平衡的单日 VaR/权益预算现在采用“正态 95% VaR 与目标历史模拟 95% VaR 取较大值”的保守口径，并在不可变建议证据中冻结两类数值、有效门禁值、模型版本和计算方法。旧快照没有历史结果时保持原正态门禁兼容，不静默伪造历史风险。
- 风险与再平衡工作台新增历史尾部卡片，展示 VaR / ES、最差日、历史回撤、主要拖累场景、偏度与超额峰度，并明确固定权重、日频再平衡和现金零收益边界。Chrome 真实生成 252 个收益观测的目标快照，经验尾部使用 13 个最差观测；桌面与 390×844 视口均可读、无页面级横向溢出，控制台无 warning/error，验收数据已清理。
- development PostgreSQL 已无损升级到 `0070`。最终质量门已通过隔离 test image 挂载当前源码与 Linux 依赖、连接全新 PostgreSQL/Redis 的 API 全量回归，Ruff、225 个 Python 源文件严格 Mypy、48 个前端测试文件/367 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置、UI 结构扫描和 `git diff --check`；隔离服务已在验证后清理。

## 2026-07-19：历史券商账单受审导入与账本隔离

- 新增迁移 `20260719_0069`、`BrokerStatementImport` 与逐行 `BrokerStatementEntry`。批次冻结来源文件 SHA-256、幂等键、期间、统计、findings、审查版本和决定；逐行保存原始/标准化数据、行哈希和物化对象引用。
- 建立 `wealthquant-broker-history-csv-v1`：支持日终余额、完整持仓、实际成交及 deposit/withdrawal 外部本金流，按记录日历史 ticker 解析永久证券身份，并从第二个快照起验证现金与证券数量逐日守恒。重复行、币种不一致、未知证券和不守恒均失败关闭。
- 只有 `admin` / `trader` 可创建、应用或驳回。应用需要乐观版本与人工理由，原子生成历史订单/成交、现金流水和不可变组合/账户/持仓/FX 快照；不修改当前账户现金或持仓，不覆盖已有正式快照，不为迁移持仓伪造策略来源或税务 lot。
- 设置中心新增模板下载、文件上传或 CSV 粘贴、批次列表、响应式移动卡片、逐行证据和应用/驳回工作流。Chrome 真实完成两日账单预检、应用、历史绩效重建和当前账户余额隔离；390×844 视口无横向溢出、控制台无 warning/error，验收数据与临时权限均已清理。
- development PostgreSQL 已无损升级到 `0069`。最终质量门已通过后端定向回归、隔离 test image 挂载当前源码和当前 Linux 依赖并连接全新 PostgreSQL/Redis 的 API 全量测试、Ruff、224 个 Python 源文件严格 Mypy、48 个前端测试文件/367 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置、UI 结构扫描和 `git diff --check`。本机 test image 重建仍受 Docker Desktop Keychain `-25293` 阻断，因此复用既有镜像而未把镜像重建记为通过。

## 2026-07-19：可解释组合优化候选与人工采纳

- 新增迁移 `20260719_0068` 和不可变 `PortfolioOptimizationRun`。运行冻结源目标、目标专属 `ready` 风险快照、投资政策、风险预算、账户集合、行业/因子载荷、协方差、参数、求解器状态、候选权重、约束证据、输入哈希和幂等键；不可行解同样持久化诊断，不丢弃失败事实。
- 新增 PyPortfolioOpt `EfficientFrontier` 受约束最低方差适配器，使用 CLARABEL 求解，并支持固定现金、单票上下限、L2 正则、最大换手、行业/因子相对中性、风险预算行业/币种/因子上下限和组合压力损失上限。优化器只输出候选，不预测短期收益，也不拥有业务政策。
- 再平衡工作台可配置换手、单票、分散强度和行业/因子中性容忍度，核对优化前后波动率、换手、HHI、逐证券权重和每一项约束的来源、范围、实际值及通过状态。采纳需要人工理由和乐观版本，且只创建新的不可变目标版本；不会直接计算建议或生成订单，新目标必须重新生成风险快照。
- Chrome 使用临时三只 A 股 ETF 组合完成“v1 风险快照 → 生成候选 → 核对 8 项约束 → 人工采纳 v2 → 重新生成风险快照 → 再次优化”闭环。真实验收发现并修复了前端幂等键超过 API 120 字符上限的问题；390×844 视口无页面级横向溢出，控制台无 warning/error，临时组合、行情、分类、载荷和脚本均已清理。
- 后端适配器、服务、API、迁移与所有者隔离测试，前端生成/采纳交互测试，以及宿主机 Ruff、220 个 Python 源文件严格 Mypy、后端全量回归、48 个前端测试文件/366 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置和 `git diff --check` 均通过；development PostgreSQL 已无损升级到 `0068`。隔离 Compose 首选命令在读取 `node:22-slim` 元数据时仍被 Docker Desktop Keychain `-25293` 阻断，未形成代码失败。

## 2026-07-19：跨币种再平衡与显式模拟换汇结算

- 新增迁移 `20260719_0066` / `0067`、`FxConversionPlan`、`FxConversionExecution` 和 `RebalanceFxRequirement`。换汇计划冻结正式 FX 记录、汇率证据、15 bps 保守点差、费用、30 分钟报价有效期、来源/目标账户、理由、乐观版本和创建幂等键；结算记录冻结一次性执行幂等键与双边现金流水。
- 再平衡从“账户必须同币种”升级为组合本位币统一计量：现金、持仓、目标差额、换手、费用和压力指标按 `RebalanceProposal.base_currency` 汇总，逐证券腿继续保存本地 `currency`、参考价和 `fx_rate`。缺少目标结算币种现金时，建议明确阻断并生成资金需求，不把估值能力冒充执行能力。
- 用户在同一工作台依次生成换汇计划、核对点差/费用并批准、执行 simulated 原子结算，再重新计算建议。执行会按固定顺序锁定两个账户，在单事务中扣减来源现金、增加目标现金并写入 `fx_debit` / `fx_credit`；重复请求只返回原结算。真实账户继续失败关闭，必须由后续券商 adapter 和回报对账实现。
- 服务、API、迁移和前端回归覆盖成本、报价/乐观锁、创建与执行幂等冲突、双边账本不重复、真实账户边界，以及 CNY 资金补足 USD 后重新计算并进入无换汇缺口状态。development PostgreSQL 已无损升级到 `0067`。
- Chrome 使用临时 CNY/USD simulated 验收组合完成“阻断建议 → 核对批准 → 原子结算 → 重算待审建议”真实链路；结算后交易总览会同步刷新两边可用现金，不再显示旧账户余额。1280px 与 390×844 均无横向溢出，移动端工作流层级正常，控制台无 warning/error；验收组合、汇率、证券、临时角色和脚本已清理。
- 宿主机等价质量门已通过 657 项后端测试、Ruff、215 个 Python 源文件严格 Mypy、48 个前端测试文件/365 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置测试和 `git diff --check`。隔离 Compose 首选命令在读取 `python:3.12-slim` 元数据前被 Docker Desktop Keychain `-25293` 阻断，未形成代码失败；development API/Web、Data/Research/Broker Worker 与 Scheduler 健康。

## 2026-07-19：策略健康每日扫描、自动暂停与检查历史

- 新增迁移 `20260719_0065`、`StrategyHealthScanRun` 与 `StrategyHealthCheck`。扫描批次按健康政策与计划日期唯一，版本检查按批次与版本唯一，冻结触发来源、结构化 findings、检查前后生命周期、自动动作和时间；当前状态摘要仍保留在 `StrategyVersion` 供准入快速判断。
- 常驻 Data Scheduler 默认每日 07:30（Asia/Shanghai）投递轻量健康任务，不依赖可选 Research Sandbox。验证证据超过 90 天进入 `attention/review_required` 而保持活动；超过 180 天、晋级失效或数据依赖阻断时保留根因、写入系统审计并自动暂停。系统不会自动恢复，同日重试复用批次并跳过已完成版本。
- 新增所有者隔离的版本检查历史 API 与 typed client；研发工作台通过 shadcn/ui Dialog/Table 展示检查时间、人工/定时/准入来源、状态、自动处置和主要发现。调度时间与开关已进入四环境样例、Compose 和配置校验。
- 626 项后端测试、Ruff、211 个 Python 源文件严格 Mypy、48 个前端测试文件/364 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置测试和 `git diff --check` 全部通过。development PostgreSQL 已无损升级到 `0065`；真实 Celery 扫描完成 2 个活动版本，1 个健康、1 个因晋级证据失效自动暂停。Chrome 真实保存并人工检查 Python 策略，历史弹窗正确展示来源、阻断、处置和根因；1280px 无横向溢出，控制台无 warning/error。

## 2026-07-19：研究图表、CodeMirror 与策略生命周期治理

- Python 研究源码输入切换为 CodeMirror 6，使用 Python 语法扩展、行号、换行和系统主题变量；新增 ECharts SVG 研究图表，覆盖策略/正式基准累计收益、买卖点、水下回撤、市场暴露、月度热力图、参数候选以及 walk-forward Fold/成本压力。
- Python 权益结果契约新增累计收益、负值水下回撤、正式基准权益和基准累计收益；旧制品字段保持可选兼容，月度收益继续由逐日收益几何链接，不从汇总指标反推时间序列。
- 新增迁移 `20260719_0064` 和 `personal-strategy-health-v1`。版本保存活动/暂停/退役状态、乐观版本、操作原因/人员/时间、健康状态、结构化 findings、政策和检查时间；恢复必须通过晋级、验证时效和数据依赖检查，退役不可恢复。
- 关联研究被重新打开或驳回时会自动撤销晋级并暂停策略。production 准入要求健康版本，每次提交继续重验并冻结健康证据；研究契约常量移入轻量模块，避免 Broker Worker 为证据复核加载 vectorbt/Numba 运行时。
- Chrome 真实保存未晋级版本并看到健康阻断，已晋级 `weekly_trend_promotion@1.0.0` 完成暂停与健康复核恢复；CodeMirror 实际编辑成功，两张回测 ECharts 均生成 SVG，2560px 无横向溢出，修复 HSL 兼容后控制台无新增 warning/error。
- 621 项后端测试、Ruff、210 个 Python 源文件严格 Mypy、48 个前端测试文件/364 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置测试和 `git diff --check` 全部通过。development PostgreSQL 已无损升级到 `0064`，API/Web 及 Research/Data/Broker Worker 全部健康并收到定向 pong。

## 2026-07-19：双路径研究证据与不可变策略版本晋级

- 新增 `StrategyVersionPromotion` 与迁移 `20260719_0062` / `0063`，形成 `wealthquant-strategy-version-promotion-v1`；后续部分唯一索引同时保持共享内置策略 code 全局唯一。晋级只接受同一用户、同一源码、市场、证券范围和数据依赖的已批准双路径扫描与 v2 walk-forward 验收，并冻结稳定参数、两条运行、复核代次、政策、环境/数据/结果哈希、代码哈希和人工说明。
- Python 策略改为用户私有命名空间：同一 code 可由不同用户独立使用；同一用户同一 code/version 的完全相同内容幂等复用，源码、参数或数据依赖不同则返回 409，要求显式新版本，避免静默覆盖正式策略。
- 研究运行被重新打开或驳回时，关联晋级自动撤销。Broker production 准入创建与每次真实提交都重新解析完整研究结果，并核对当前契约、质量政策、复核代次、冻结源码、稳定参数和数据依赖；未晋级、已撤销或证据漂移的 Python 版本失败关闭。内置策略保留显式兼容语义。
- 研究工作台可自动匹配同源码探索运行、展示晋级前置条件、提交人工说明并显示晋级证据；策略列表在刷新后展示用户版本。真实 Chrome 验收发现月度模板无法保证 20 交易日 Fold 有成交，默认模板因此改为周频纯目标权重策略。
- development 真实链路完成 135/135 个点时前缀、14/14 个目标信号、双路径订单重放、3/3 个样本外 Fold 和 3/3 笔订单核对；样本外收益 20.03%、正式基准超额 17.28%，2× 成本仍通过。两条运行人工批准后成功生成 `weekly_trend_promotion@1.0.0` 与晋级证据，刷新后第三个用户策略正常恢复，浏览器控制台无 warning/error。
- 619 项后端测试、Ruff、208 个 Python 源文件 Mypy、48 个前端测试文件/362 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置、UI 结构扫描和 `git diff --check` 均通过；development PostgreSQL 已无损升级到迁移 `0063`，API/Web 和 research/data/broker Worker 健康检查通过。

## 2026-07-19：纯目标权重、vectorbt 快速扫描与三重一致性审计

- 新增 `python_vectorized_scan` 持久化任务、异步 API 和 `wealthquant-vectorized-target-weights-v1` 契约。策略通过 `build_target_weights(data, parameters)` 输出无副作用的稀疏目标权重矩阵；列、日历、有限值、单证券及组合权重均严格校验，`NaN` 与明确清仓 `0` 保持不同语义。
- `vectorbt-target-weight-scan-v1` 支持最多 100 个候选，按次日开盘目标百分比、fractional units、比例佣金和滑点快速初筛；最多 20 个短名单候选再由 WealthQuant 事件引擎按 A 股整数手、最低佣金和正式执行语义精确复排。最终候选以 exact 指标选择，界面并列披露 fast / exact 排名、收益和成本模型，避免把近似扫描包装为可成交回测。
- 选中候选执行三重审计：逐交易日截断数据并重建代码命名空间的 `wealthquant-point-in-time-prefix-audit-v1`，纯权重与事件 `order_target_percent` 的 `wealthquant-target-weight-signal-comparison-v1`，以及精确事件订单带的 `wealthquant-engine-comparison-v1`。未来数据泄露、执行日漂移、权重差异或组合记账超差任一项都会阻断。
- 新质量政策 `personal-medium-low-frequency-vectorized-scan-v1` 明确全样本参数搜索只属于探索：即使三重审计通过，运行也保持 `review` 且 `promotion_eligible=false`，必须继续执行 v2 walk-forward。正式运行保存目标权重、双路径验证、候选、结果、冻结快照、manifest 和日志等 7 类制品，前端支持提交、取消、刷新恢复和证据查看。
- 616 项后端测试、Ruff 与 207 个 Python 源文件 Mypy，48 个前端测试文件/360 项用例、ESLint、TypeScript、Next.js production build、CLI、四环境 Compose 配置测试、UI 结构扫描和 `git diff --check` 均通过。Chrome 在 development 真实扫描 6 个候选并精确复排 5 个，完成 135/135 个点时前缀、3/3 个目标信号和 2/2 笔订单重放；正式运行、需关注质量状态、7 个制品与非晋级披露在刷新后完整恢复。390px 与 1440px 均无横向溢出，控制台无 warning/error。

## 2026-07-19：vectorbt 订单重放与双引擎一致性门禁

- 正式策略验收契约升级为 `wealthquant-walk-forward-validation-v2`，质量政策升级为 `personal-medium-low-frequency-validation-v2`。历史 v1 结果保持不可变；Web 恢复 v1 时会明确补充“缺少双引擎证据”的阻断状态，不把旧通过状态冒充 v2 准入。
- 接入官方 `vectorbt 1.1.0`，新增 `wealthquant-engine-comparison-v1` / `vectorbt-order-replay-v1`。每个样本外 Fold 把事件引擎已成交订单带交给 vectorbt 独立重放组合现金、持仓和逐日估值，并核对最终权益相对差、总收益 bps 差、最大逐日权益相对差和订单数量。
- 默认容忍度为最终/逐日权益相对差不超过 1 bp、总收益差不超过 1 bp、订单数完全一致。任何 Fold 超差、无成交、无权益或同日同证券多笔成交等当前契约不支持的形态都会形成 `dual_engine_consistency` blocking finding，不回退为单引擎通过。
- 双引擎版本、重放模式、逐 Fold 差异、阈值、检查结果和不支持原因进入 `strategy_validation` 制品、`ResearchRun` 指标和质量政策快照。研究工作台展示引擎版本、通过窗口、订单核对和最大差异，并在历史 v1 或不支持场景提供可执行的重跑说明。
- vectorbt/Numba 运行时在只读研究镜像和沙箱内统一把编译缓存写入 `/tmp/numba-cache`，并把 OpenBLAS、BLIS、MKL、OMP、Numba、NumExpr 和 Accelerate 线程固定为 1。该约束同时进入普通子进程、强隔离 Gateway 容器、镜像和 Compose，避免数值库默认线程池触碰研究进程上限或让单任务抢占个人服务器；凭证仍只按原沙箱白名单传递。
- 该阶段适配器只验证同一规范成交带在两套组合记账引擎中的一致性，不宣称 vectorbt 独立生成了相同信号；当时纯信号向量化契约和快速参数扫描仍属 P4 后续，现已由上节所述切片补齐。验证运行与不可变策略版本的晋级绑定完成前仍不开放 PaperBroker。
- 最终质量门已通过 609 项后端测试、206 个 Python 源文件 Mypy、Ruff、48 个前端测试文件/357 项用例、ESLint、TypeScript、Next.js production build、CLI 和四环境 Compose 配置测试。Chrome 在 development 真实提交 v2 任务并经历一次 OpenBLAS 线程上限失败，修复后同一流程在 13.05 秒内完成：3/3 个样本外 Fold、3/3 笔订单核对、vectorbt 1.1.0 最大收益差 `0.00000000 bps`、最大日权益差 `0.00%`，同时保存 5 个制品；刷新后结果、质量政策、快照清单和空 stdout/stderr 执行日志均可恢复。2560px 页面无横向溢出，控制台只有 React development info、没有 warning/error。Docker Desktop Keychain `-25293` 仍阻断新镜像构建，因此本轮运行验收复用既有 development 镜像、源码挂载和共享 venv；依赖锁与 Dockerfile 已就绪，但不能把未完成的新镜像构建记为通过。

## 2026-07-19：样本外 walk-forward 与成本压力验收

- 新增 `python_strategy_validation` 异步任务和 `wealthquant-walk-forward-validation-v1` 契约。服务按交易日构造滚动或锚定训练窗口，在每个训练窗口内独立执行参数扫描，并用选中参数运行完全后置的样本外窗口；训练期收益不会进入样本外汇总。
- 回测运行器开始严格按请求日期选择实际交易日，同时保留训练历史供样本外首日因子预热；策略在 `initialize()` 声明的佣金基点、最低费用和滑点可由 1×、1.5×、2× 压力倍数一致放大。零成本策略会明确阻断，不允许以无成本结果通过验收。
- 样本外日收益跨 Fold 几何链接，正式基准和超额收益、回撤、交易次数、参数选择众数稳定度及最高成本收益进入版本化质量政策。Fold/交易不足、样本外或超额收益不为正、基准缺失、回撤超过 35%、稳定度低于 50% 或 2 倍成本收益不为正均形成 blocking finding。
- 正式 `ResearchRun` 保存验证配置和汇总指标；完整结果与独立 `strategy_validation` 制品保存逐 Fold 日期、参数、训练/样本外指标和成本压力。研究工作台可配置窗口并查看验收状态、样本外指标、成本表、滚动证据和恢复建议。
- 完整质量门已通过隔离 test image 挂载当前源码的 API 全量测试、205 个 Python 源文件 Mypy、Ruff、48 个前端测试文件/356 项用例、ESLint、TypeScript、Next.js production build 和 `git diff --check`。Chrome 在 development 真实提交 60/20/20 窗口、两组候选参数及 1×/1.5×/2× 成本压力，生成 3 个样本外 Fold、22.60% 样本外收益、19.84% 超额收益和 100% 参数稳定度；2× 成本收益 22.33%，刷新后正式结果、质量门禁和 5 个制品均可恢复。1280px 结果区无横向溢出，控制台无 warning/error；图形化验收发现的窄栏逐字换行已通过更晚的双栏断点和两列指标布局修正。
- 当前切片尚不宣称完成 PaperBroker 准入：vectorbt 快速适配、事件引擎对照、数值容忍度和策略版本绑定仍在 P4 后续范围。

## 2026-07-19：Carino 链接的持有期因子绩效归因

- 区间绩效升级为 `performance-review-v5`，新增 `carino-linked-factor-attribution-v1`。服务按每个已对账交易日选择当时有效的版本化风险预算，只处理已启用的 `WQ_RESEARCH_*` 发布模型，并将发布 ID、模型代码、版本、知识时间、来源哈希和回归模型版本返回给客户端。
- 每日归因使用账本冻结的期初证券本位币市值占组合期初权益的权重，读取因子收益对应 `exposure_date` 的不可变证券载荷，分别计算因子、行业和截距贡献。实际组合日收益与模型项差额保留为未解释收益，明确涵盖特异收益、交易时点、费用、汇兑和未覆盖证券，不把对账残差包装为 alpha。
- 区间贡献使用 Carino 几何链接，因子、行业、截距和未解释贡献在 8 位收益精度下严格等于区间 TWR；API 同时返回交易日覆盖率、平均期初风险资产覆盖率、逐日对账点和降级 findings。模型或载荷不完整时返回 `partial` / `insufficient`，没有研究模型时返回 `not_configured`。
- 复盘工作台新增持有期因子归因卡片，展示归因状态、TWR 对账收益、交易日/资产覆盖率、主要因子与行业贡献、截距和未解释项，并提供研究模型发布和风险预算配置恢复入口。界面明确标注结果属于基于冻结发布版本的事后解释，发布日可能晚于被解释区间。
- 最终质量门已通过：后端定向回归 15 项、隔离 test image 挂载当前源码的 API 全量测试、204 个 Python 源文件 Mypy、Ruff、48 个前端测试文件/355 项用例、ESLint、TypeScript、Next.js production build 和 `git diff --check`。Docker Desktop Keychain `-25293` 仍会阻断 test image 的重复构建，但既有 test image 已挂载当前源码并使用全新 PostgreSQL 数据库完成全量测试，不把凭证阻断误记为代码失败。Chrome 在 development 真实加载 3 个已对账交易日，桌面与 400px 移动视口均正确展示 1.70% 对账收益、100% 日/资产覆盖率、质量因子、银行行业、截距与未解释收益；移动端无横向溢出，控制台无 warning/error。

## 2026-07-19：行业控制加权因子模型与特异风险

- 历史因子研究标签扩展为系统可信横截面证据：除下一交易日收益外，系统从载荷日前 20 个可见交易日成交额生成平方根回归权重，并按当时可知的正式分类解析行业；策略输出中的同名字段不会覆盖生产证据。外部 Qlib CSV/Parquet 可显式映射权重和行业列，但行业固定标记为 `external_review` 并继续要求人工审阅。
- 因子收益模型升级为 `industry-controlled-wls-next-session-v2`：以成交额权重执行带截距和行业虚拟变量的加权最小二乘，参考行业编码与加权零和行业收益消除共线性；逐期冻结截面大小、有效样本量、参考行业、行业收益、R²、残差波动和完整输入血缘。缺少完整权重/行业证据时明确降级，不静默伪装为高级模型。
- 新增 `bayesian-shrunk-residual-volatility-v1` 特异风险：按证券累计回归残差，以 20 个观测的先验强度向发布横截面中位数收缩，形成逐证券年化特异波动率和观测数。目标风险投影把 `bᵀFb` 与 `Σwᵢ²σ²εᵢ` 合并为完整建模方差，并分别保存因子和逐证券特异风险贡献。
- `FactorModelRelease`、`RiskSnapshot`、API 和前端类型同步冻结回归权重口径、行业控制/分类状态、特异模型/状态、因子/特异/完整建模波动和建模/资产方差比例。再平衡工作台以状态标签、六项核心指标和三列贡献卡展示结果；重新进入页面或切回目标时自动恢复最近的持久化风险快照。
- 迁移 `20260719_0061` 增加发布和风险快照高级因子字段，旧记录使用明确的 `insufficient` / `not_applicable` 默认值，不伪造历史结果。development PostgreSQL 已实际从 `0060` 升级到 `0061`，API、Web、Data/Research/Broker Worker 与 Scheduler 健康。
- 高级因子风险主体完成后，完整 `test verify` 已通过 Ruff、203 个 Python 源文件 Mypy、API 全量测试、48 个前端测试文件/354 项用例、ESLint、TypeScript、Next.js production build、CLI 与四环境 Compose 配置测试。随后新增快照自动恢复兼容回归，最终前端全量为 48 个文件/355 项用例，TypeScript、ESLint 与 production build 再次通过；最终隔离套件重复构建在执行测试前被本机 Docker Desktop Keychain `-25293` 凭证错误阻断，未出现代码门禁失败。Chrome 在 development 真实生成并恢复目标风险快照，桌面与 400px 自适应移动视口均可读，无横向溢出；高级状态、指标、因子贡献和特异风险贡献均正确呈现。

## 2026-07-19：历史因子收益、收缩协方差与 Qlib 受审导入

- Python 研究运行的因子记录由系统补充下一交易日收盘到收盘收益标签。标签只读取冻结研究行情和正式复权因子，覆盖策略自行写入的同名字段，并保存当前/下一日价格、复权记录 ID/哈希和标签状态；缺少正式复权证据时不生成可用标签。
- `FactorModelRelease` 从单日载荷发布扩展为完整历史发布：每个日期继续独立验证永久身份、共同因子目录和横截面 zscore；至少 20 个合格日期、每期至少 10 只证券时，按“截面岭回归 + Ledoit–Wolf 收缩”估计日频因子收益和年化因子协方差/相关系数。历史不足仍可发布并执行暴露硬门禁，但明确标记 `insufficient`，不会伪造因子风险。
- 发布哈希现在覆盖原始历史载荷、收益标签、模型版本、逐期因子收益和协方差结果；模型版本变化或任一历史输入变化都会形成新的不可变 `model_code`。逐日载荷继续写入 `factor_exposure_records`，不再只保留最后一个横截面。
- 目标风险快照会在动态研究模型启用时读取目标冻结载荷，计算组合因子暴露、因子年化波动、因子/资产方差比例和逐因子方差贡献，并冻结发布版本、模型版本、载荷记录及矩阵血缘。资产协方差与因子历史成熟度相互独立，因子历史不足不会把可用的资产风险结果伪降级或伪升级。
- 新增 `wealthquant-qlib-factor-converter-v1`：接收 Qlib DataFrame 导出的 CSV/Parquet，校验列、永久身份、重复项和有限值，按日期执行 MAD 去极值与横截面 zscore，并转换成同一正式制品契约。导入只能附加到当前用户尚未审批的已完成研究运行；同哈希幂等复用，不同制品禁止覆盖，并自动把研究质量状态置为人工审阅。
- 再平衡工作台在生成目标风险快照后展示因子风险成熟度、目标资产/因子波动、方差解释比例、组合暴露和贡献；研究发布列表显示历史覆盖日期数与因子风险状态。迁移 `20260719_0060` 增加发布历史、因子风险结果和快照归因字段。
- 统一隔离 `test verify` 已通过 Ruff、203 个 Python 源文件严格 Mypy、API 全量测试、48 个前端测试文件/354 项用例、ESLint、TypeScript、Next.js production build、CLI 与四环境 Compose 配置测试；额外边界测试确认关闭因子门禁时不会要求动态载荷。development PostgreSQL 已从 `0058` 实际升级到 `0060`，API、Web、Data/Research/Broker Worker 与 Scheduler 健康。Chrome 真实注册并初始化模拟账本，验收研究策略验证和目标与再平衡空态；`record_factor`、因子门禁可见，1280px 与 390×844 无横向溢出，控制台无应用 warning/error。临时账号、组合、会话和审计已清理。

## 2026-07-19：经研究审批的横截面因子模型发布

- Python 研究 API 新增 `record_factor()`，按永久 `instrument_id` 输出因子代码、名称、公式、zscore 载荷、观测数和日期；普通策略记录与正式因子记录保持分离。研究运行完成后，系统把规范记录拆成独立 `wealthquant.factor-exposures.v1` 制品，继续复用既有对象存储、压缩、SHA-256 和用户隔离边界。
- 新增不可变 `FactorModelRelease`。只有质量状态为 `ready` / `review` 且人工复核为 `approved` 的研究运行可以发布；发布校验制品哈希、永久身份、市场/代码、重复项、共同覆盖、至少 3 个横截面证券，以及每个因子的 zscore 均值和标准差。相同输入幂等复用，同一运行/日期不能改名、覆盖或伪造新版本。
- 发布动作生成带日期和内容哈希的全局唯一 `model_code`，并将逐证券载荷写入既有 `factor_exposure_records`，血缘冻结研究运行、复核版本、结果哈希、制品 ID/SHA、发布 ID/哈希和公式。动态模型由用户隔离，不能读取其他用户发布的载荷。
- 风险预算可选择内置 V2 或当前用户发布的研究模型；研究因子目录、名称和 σ 单位从正式发布版本驱动，目标保存与再平衡继续使用同一陈旧期、组合上下限、逐仓位绑定和二次证据复核。
- 研究工作台可在批准后发布模型并显示不可变代码；再平衡工作台可直接选择版本并维护动态 zscore 门禁。迁移 `20260719_0059` 新增发布表和载荷发布关联，不改写既有内置因子记录。
- 本地质量门已通过 Ruff、197 个 Python 源文件 Mypy、API 全量测试、SQLite `0059` 升降级、48 个前端测试文件/354 项用例、ESLint、TypeScript、Next.js production build 和 UI 结构扫描。development PostgreSQL 实际升级及 Chrome 图形化验收仍需在执行授权恢复后完成，当前不把静态验证冒充运行时验收。

## 2026-07-19：基准相对市场 Beta 与可扩展因子限制

- 默认因子模型升级为 `WEALTHQUANT_STYLE_RISK_V2`，新增 `market_beta_252d`。Beta 使用投资政策绑定的正式基准，在证券与基准至少 253 个共同价格点上计算 252 日简单收益协方差/基准方差；基准未绑定、共同样本不足、基准方差为零或任一侧点时复权缺失均失败关闭。
- Beta 载荷同时冻结证券与基准的永久身份、市场/代码、日线值与记录 ID、复权记录/哈希、共同日期、模型公式和知识时间。V1 继续支持既有波动率/动量目标重放，但明确拒绝 Beta，避免无版本升级改变历史解释。
- 新风险预算默认包含 60 日波动率上限、12-1 动量下限和 252 日市场 Beta 上限 1.30。迁移 `20260719_0058` 只升级新记录的数据库默认模型与限制，不改写既有预算版本。
- 工作台因子限制改为基于支持目录的可增删列表，分别维护每个因子的上下限和正确单位；Beta 没有正式政策基准时显示恢复动作。预算摘要与目标持仓对 Beta 使用倍数而非百分比展示。
- 同步修正本页既有协方差、流动性和批量审批复选框，统一使用 `FieldLabel`、稳定 `id` 与 `flex + gap`，保持 shadcn/ui 可访问性边界。
- 完整 `test verify` 已通过 Ruff、196 个 Python 源文件 Mypy、API 全量测试、48 个前端测试文件/353 项用例、ESLint、TypeScript、Next.js production build、CLI 与 Compose 配置测试；Beta 领域另通过 40 项定向回归。development PostgreSQL 已升级到 `20260719_0058 (head)`，API、Web、Data/Research/Broker Worker 与 Scheduler 健康。Chrome 真实启用并保存三类因子门禁，确认缺基准恢复提示、Beta 动态增删与 `1.30倍` 摘要，1280px 页面无横向溢出或运行时遮罩；临时账号、账本、会话和审计数据已清理。

## 2026-07-19：点时价格风格因子与目标因子风险门禁

- 新增 `WEALTHQUANT_PRICE_STYLE_V1`：只使用目标日截止前已知的正式日 K 与逐日复权因子，计算 60 日年化实现波动率和 12-1 动量。每条载荷保存模型、公式、观测数、输入日线 ID、复权因子版本/哈希、`as_of`、`known_at` 与 SHA-256；缺少复权、历史长度不足或不支持的模型/因子失败关闭，不回退到未复权价格。
- 风险预算新增因子模型、载荷最大陈旧天数与通用上下限列表，默认门禁关闭。启用后，目标保存自动生成或复用不可变载荷，按目标权重聚合组合因子暴露并检查上下限；现金因子暴露按零处理。
- 目标逐仓位通过 `target_position_factor_exposures` 绑定原始载荷记录，`target-exposure-gates-v2` 同时冻结组合因子暴露、记录 ID 和日期。再平衡计算从绑定记录重建证据并与目标快照逐字段比较，避免后续数据或字段漂移绕过预算。
- 工作台新增因子门禁卡片，可维护波动率上限、动量下限和陈旧天数；当前预算摘要与目标证券标签展示实际因子边界和冻结载荷。迁移 `20260719_0057` 不伪造历史目标因子证据，既有预算默认关闭门禁。
- 完整 `test verify` 已通过 Ruff、196 个 Python 源文件 Mypy、API 全量测试、48 个前端测试文件/352 项用例、ESLint、TypeScript、Next.js production build、CLI 与 Compose 配置测试；最终日线修订哈希增强另通过 35 项领域定向回归。development PostgreSQL 已升级到 `20260719_0057 (head)`。Chrome 真实保存 42% 波动率上限、-15% 动量下限和 5 天陈旧期，预算摘要正确回显；1280px 页面无横向溢出或运行时错误，临时验收数据已清理。

## 2026-07-19：正式行业分类与目标行业/币种暴露硬门禁

- A 股 `cn_a_instruments` 同步开始读取 TuShare `industry`，并追加为 `InstrumentClassification` point-in-time 记录；分类保存体系、层级、provider、内容哈希、有效期、`known_at` 和 `ingested_at`，同内容重放幂等复用，AKShare 无法提供正式分类时不猜测补值。
- 版本化 `RiskBudget` 新增 `enforce_exposure_limits`、单一行业/币种权重上限和行业分类体系。目标保存按目标日知识截止选择正式分类，逐仓位冻结币种、行业、分类体系和记录 ID；`target-exposure-gates-v1` 证据保存行业/币种权重、现金本位币假设、分类记录 ID 与缺失项。
- 启用门禁后，分类或市场币种缺失、行业超限、含现金的币种超限均失败关闭。再平衡计算从不可变目标仓位重建暴露并与目标快照比较，防止分类或冻结字段漂移后继续生成建议。
- 工作台可显式启用门禁并维护两个上限，当前预算摘要显示限制，目标快照逐证券显示冻结行业与币种。迁移 `20260719_0056` 仅回填旧目标可证明的市场币种，旧行业与分类记录保持空值，门禁默认关闭。
- Chrome 验收还定位并修正交易总览默认日期使用容器 UTC `date.today()` 的问题；现在统一使用北京时间日期，避免北京时间凌晨新政策生效日在今天、目标日却落到昨天。分类同内容重放保持幂等，“银行→金融→银行”回归则追加第三个正式版本。
- 隔离 `test verify` 已通过完整 API 测试、195 个源码文件 Mypy、Ruff、48 个前端测试文件/352 项用例、ESLint、TypeScript、Next.js production build、CLI 与四环境 Compose 配置测试；后续分类回归和北京时间修复另通过领域定向回归与静态检查。development PostgreSQL 已升级到 `20260719_0056 (head)`。Chrome 真实保存 55% 行业/100% 币种预算和三行业目标，数据库确认分类记录 ID 与暴露权重完整冻结；把行业上限降至 25% 后旧目标立即失效，新目标被明确阻断。1280px 页面无横向溢出和 Next.js 运行时错误遮罩，验收同时发现并修正 55% 回显为浮点长尾的问题；临时用户、组合、目标、分类和证券已清理。

## 2026-07-19：同币种多账户再平衡与订单账户冻结

- 再平衡请求新增最多 20 个 `account_ids`，组合层聚合所选账户现金、持仓和可靠活动订单后只计算一次目标差额，不让每个账户独立追目标权重。账户层先按可卖数量拆分卖出，再优先已有持仓并按可用现金拆分买入；跨币种账户集合和证券币种不匹配继续失败关闭。
- 风险快照可使用相同 `account_ids`，建议审批和转单会复核账户集合、聚合现金与持仓仍和冻结快照一致。输入快照保存逐账户现金、持仓、活动订单与分配证据。
- 迁移 `20260719_0055` 新增 `RebalanceProposal.account_ids`、`RebalanceLeg.account_id` 和 `OrderPlan.planned_account_id`。旧建议回填为原单账户集合，旧调仓腿关联原建议账户；新转单逐腿继承账户，订单提交到其他账户会被服务端拒绝。
- 工作台默认选择当前账户同币种的全部组合账户，风险快照与建议共享选择；不同币种账户显式提示分开计算。建议表显示逐腿执行账户，订单计划显示冻结账户并自动按该账户提交。
- 已通过 573 项后端测试、194 个源码文件 Mypy、Ruff、352 项前端测试、ESLint、TypeScript、Next.js production build、SQLite 迁移往返和 `git diff --check`。development PostgreSQL 已升级到 `20260719_0055 (head)`；Chrome 图形化验收确认两个同币种账户默认选择、独立切换、计算结果逐腿账户展示和桌面无横向溢出，控制台无应用 warning/error；混合币种提示和请求隔离由 Vitest 自动化测试覆盖。

## 2026-07-19：可版本化交易费用组件与统一成本证据

- 新增 `transaction-cost-v2`：券商佣金可组合成交额基点、每股费率、最低/最高费用和取整单位；监管组件分别声明买卖方向、成交额/数量基础、费率、上下限以及四舍五入/向上取整。没有 v2 标识的冻结快照继续按 v1 解释，历史订单不会因默认费率更新而改变。
- 2026-07-19 按官方来源核验默认模板：A 股过户费和卖出印花税；港股印花税、SFC/AFRC 征费、交易费与交收费；美股 2026 Section 31 和 FINRA TAF。港股印花税逐笔向上取整至 1 港元，FINRA TAF 按股且每笔最高 9.79 美元。
- 新增 `20260719_0054` 迁移，在再平衡腿、订单计划和成交保存逐项费用明细。订单预占使用 v2 总支出；simulated 分笔成交按订单累计费用分配本笔差额，最低费、取整和单笔封顶不会因拆单重复；券商成交保留回报费用事实。
- 回测费用入口可直接消费同一 v2 profile；交易工作台把佣金/每股费率/上下限作为账户合同参数，把监管费用显示为只读组件，并在建议、计划和成交处解释具体费用名称与金额。
- 已通过 570 项后端测试、194 个源码文件 Mypy、Ruff、351 项前端测试、ESLint、TypeScript、Next.js production build、Compose/CLI 配置测试和 `git diff --check`。development PostgreSQL 已升级到 `20260719_0054`；Chrome 真实保存 v2 政策并以 1,000 股、10.50 元创建 A 股计划，页面与数据库一致显示佣金 5.00 元、过户费 0.11 元、预计支出 10,510.41 元，1280 宽度无横向溢出且控制台无 warning/error；临时账号、会话、账本、计划和审计已清理。

## 2026-07-19：A 股停复牌正式数据与同交易日订单门禁

- 新增 TuShare `suspend_d` provider 契约与 `cn_a_trading_statuses` DataHub 数据集。成功完整日清单为全部当日有效股票/ETF 生成显式 `trading` / `suspended` / `resumed`，日内停牌保存起止边界，不以成交量为零猜测状态。
- `InstrumentTradingStatus` 继续使用 `effective_at` / `known_at` / `ingested_at` point-in-time 语义；重复同步幂等复用，上游删除或修改日内边界时追加较晚可知的校正版，不覆盖历史决策证据。
- 数据任务要求请求区间的自然日历完整，未知证券、休市日事件、无效时间段和上游失败均失败关闭；失败 `DataJob` 与 `TRADING_STATUS_SYNC_FAILED` 质量问题会保留，逐条新增状态写入 lineage。
- A 股启动引导、通用数据项工作台和立即执行 API 已接入该数据集。独立 Data Scheduler 在工作日 08:45、09:20、12:50 投递，Data Worker 默认回看 7 天；Worker 可读取 TuShare 凭证，Scheduler、Research、Broker 和 Web 不接收该凭证。
- DataHub 可用性判定不再把“只选主源、无 Token/无成功任务”冒充为可用；未探测 provider、等待首次同步、失败和超过 4 小时 SLA 均提供不同状态与恢复动作。
- production 的 paper/实盘订单除缺失状态外，还会把前一交易日状态判定为 `instrument_trading_status_stale`；提交快照冻结状态生效日期、是否同日和新鲜度。
- 同时消除全量回归发现的券商对账证据格式波动：成交数量、价格、佣金和税费统一按四位小数序列化，不因 ORM 刷新时机产生 `2` / `2.0000` 差异。
- 已通过 565 项后端测试、194 个源码文件 Mypy、Ruff、351 项前端测试、ESLint、TypeScript、Next.js production build、Compose/CLI 配置测试和 `git diff --check`。真实容器确认 Data Worker 只监听 `data` 并注册 FX/停复牌两个任务，Data beat 使用 Asia/Shanghai 且三次停复牌计划均进入 `data` 队列。Chrome 真实验收完成“筛选停复牌 → 选择 TuShare 主源 → 检查立即同步日期表单”，由此发现并修正无 Token/无同步证据的假可用状态；390 × 844 视口 `scrollWidth = clientWidth = 390`，控制台无应用 warning/error。临时用户、会话、审计和主源选择已清理。

## 2026-07-19：Federal Reserve H.10 官方 FX 自动同步

- 新增固定官方域名的 FRED CSV provider：`DEXCHUS` 形成 USD/CNY，`DEXHKUS` 形成 USD/HKD；HKD/CNY 由同日 `DEXCHUS ÷ DEXHKUS` 派生并作为带双源证据的直接记录落库，运行时估值不临时做三角换算。
- 官方值内容、币种对、日期和转换版本共同生成 `source_hash`；重复同步幂等复用，官方修订追加不可变版本。单次任务保存获取/新增/复用/失败计数、逐条 `DataLineageEvent`、来源 URL、原值和派生公式。
- `global_fx_rates` 新增 `fred_h10` 正式选择，优先级高于人工 fallback。最大陈旧期改为 provider policy：人工 7 天，H.10 因周一发布上一营业周而为 10 天；选择结果和风险血缘冻结实际 policy。
- 设置页新增“同步官方历史”，默认回补两年并展示任务结果；独立 Data Scheduler 每周二 08:30 自动投递，Data Worker 默认回看 45 天吸收发布和修订。两者不依赖可选的研究执行 profile，且按最小权限不接收 JWT、券商密钥或研究沙箱凭证。间隔或新鲜度越界生成可操作质量问题，失败任务保留。
- API 新增 `POST /api/v1/market-data/fx-rates/sync`；DataHub 外汇目录改用真实 FX schema 和 FRED 映射。运行参数、权限、恢复方式和官方来源已写入 DataHub、部署、配置、API、领域与投资工作流文档。
- 已通过 556 项后端测试、192 个源码文件 Mypy、Ruff、349 项前端测试、ESLint、TypeScript、Next.js production build、Compose/CLI 配置测试和 `git diff --check`。真实容器确认 Data beat 使用 Asia/Shanghai 每周二 08:30、Data Worker 只注册 FX 任务、Research Worker 不再注册 FX，统一健康命令收到两个专用 Worker 的定向 pong。Chrome 真实回补两年得到 1,482 条正式 FX 与 2,964 条逐任务血缘；第二次同步新增 0、复用 1,482，桌面与 390 × 844 移动端无横向溢出且控制台零应用 warning/error。临时用户、任务、血缘、汇率、选择和 provider 已清理。

## 2026-07-19：跨币种本位币协方差风险

- 风险快照升级为 `pypfopt-ledoit-wolf-base-currency-v2`。证券仍先形成点时复权价格序列，再按每个共同估值日可知的正式 FX 换算到 `Portfolio.base_currency`；外币现金和当日持仓估值使用同一 provider 与换算方向。
- 新增回看窗口 FX 选择器：按数据源优先级选择单一 provider，支持直接/倒数币种对和同日不可变修订，最多沿用 7 个自然日；任一目标日缺失、陈旧或 provider 停用即失败关闭，不用当前汇率回填历史。
- `RiskSnapshot.data_lineage` 冻结币种对、provider、换算方法、目标估值日数量、实际汇率日期及全部 record ID；持仓证据同时保存本币价格/市值、当日 FX 与本位币价格/市值。
- 风险工作台明确显示“本位币收益矩阵”，列出每组 FX 的数据源、直接/倒数方法和覆盖估值日数量；空态也提示跨币种组合必须先补齐完整回看窗口 FX。
- 已通过 543 项后端测试、348 项前端测试、Ruff、Mypy、ESLint、TypeScript 和 production build。Chrome 以 CNY 本位币、中美两只证券和 USD 现金真实生成 180 个共同收益观测的 `ready` 快照：总权益 359,143 CNY，181 条 FX record 完整冻结，桌面与 390 × 844 移动端均可读，浏览器无应用错误或警告；临时用户、组合、证券、行情、FX 和风险快照已清理。

## 2026-07-19：正式 FX、分币种账户与币种归因

- 迁移 `0053` 新增不可变 `FxRateRecord` 与 `FxRateLedgerSnapshot`，冻结当期/前期汇率、原始 record、日期和直接/倒数换算方式；旧本位币快照只补汇率 1，不伪造外币事实。
- 正式 FX 使用 `global_fx_rates` 数据源选择，要求两个不同汇率日期、最新值不超过 7 天，仅支持直接或倒数币种对；人工录入必须保存可核验来源、知识时间和内容哈希。
- 每日账本升级为 `portfolio-ledger-eod-v2`，绩效升级为 `close-to-close-lot-ledger-v4`，区间分析升级为 `performance-review-v4`。外币现金和证券按前期/当期冻结汇率换算，现金汇兑损益单独归因，逐币种合计与本位币总盈亏对账。
- 组合摘要按本位币换算各账户与持仓；设置页新增 FX 版本表、正式汇率录入和 CNY/HKD/USD 模拟账户创建。外币账户要求先有两期 FX，初始资金写入 `deposit` 现金流水。
- 已通过 PostgreSQL `0052 -> 0053`、本地 SQLite `0049 -> 0053`、迁移往返、539 项后端测试、348 项前端测试、Ruff、Mypy、ESLint、TypeScript 和 production build。Chrome 真实验收覆盖桌面与 390 × 844 移动端，并完成“创建组合 → 录入两期 USD/CNY → 创建 USD 子账户 → 冻结 1 组 FX → 重建日度绩效 → 查看 CNY/USD 币种归因”闭环；数据库核对期末权益 135,600 CNY、外部现金流 35,600 CNY、TWR 0%，浏览器无应用错误或警告，临时用户、组合、汇率、账户和绩效记录已清理。

## 2026-07-18：市场与行业区间盈亏归因

- 日度绩效升级为 `close-to-close-lot-ledger-v3`，逐证券归因额外冻结绩效当日持仓记录中的行业分类；缺少分类时保留“未分类”，不使用当前行业信息回写历史。
- 区间分析升级为 `performance-review-v3`，按市场和行业聚合每个 `ready` 日度记录中的逐证券净盈亏、费用、覆盖交易日和标的数量。
- 归因条形使用逐证券日净盈亏绝对值之和计算“盈亏活动占比”，即使正负贡献在区间净额中相互抵消，也能暴露主要风险来源；同时保留可加总的净盈亏金额。
- 前端在月度收益矩阵后增加区间盈亏归因，明确该结果是账本金额归因，不冒充需要正式基准权重的 Brinson 归因或因子收益归因。
- 全量回归发现并修复风险预算测试的固定日期泄漏：用例改用当前中国日期，避免跨午夜后默认政策与待建预算错开。
- 已通过 536 项后端测试、346 项前端测试、Ruff、Mypy、ESLint、TypeScript 和 production build。Chrome 真实验收覆盖桌面与 390 × 844 移动端，确认正负贡献、费用、覆盖范围和活动占比条清晰可读、无横向溢出，应用无错误或警告；临时用户、组合和绩效记录已清理。

## 2026-07-18：资金加权收益、月度矩阵与回撤恢复

- 区间分析升级为 `performance-review-v2`：在 TWR、政策基准和水下回撤之外，增加 Modified Dietz 资金加权收益、外部净现金流、最大回撤恢复日期/天数和当前水下持续天数。
- 资金流水当前只有日期粒度，模型 `modified-dietz-date-midpoint-v1` 明确按当日中点加权；不把估算结果包装成具有日内时间戳的 XIRR。
- 新增月度几何收益矩阵、最佳/最差单日、上涨日占比和前 5 上涨日集中度，帮助识别收益是否依赖少数交易日。
- 年化收益、年化波动、跟踪误差和信息比率增加至少 20 个有效交易日的展示门槛，避免把极短样本机械年化成误导性数字。
- 前端把资金加权、恢复期、现金流与收益集中度纳入指标层，并用年度 × 月份矩阵表达月度节奏；无观测月份保持空白，不补零。
- 已通过 536 项后端测试、346 项前端测试、Ruff、Mypy、ESLint、TypeScript 和 production build。Chrome 真实验收覆盖桌面与 390 × 844 移动端：短样本年化指标保持空白，TWR/MWR、双层绩效曲线、月度矩阵和账本操作区均可读，窄屏矩阵可横向浏览，应用无错误或警告；临时用户、组合和绩效记录已清理。

## 2026-07-18：每日账本快照与历史绩效恢复

- 迁移 `0052` 新增不可变 `PortfolioLedgerSnapshot` 及账户、持仓、FIFO 批次明细；同一日期按输入哈希幂等复用，账本变化追加新代次，不覆盖旧快照。
- 快照只允许从当日当前账本生成，冻结来源账户、持仓、批次和永久证券身份；禁止把今天的状态写成过去，历史日期也不做近邻快照替代。
- 日度绩效重建统一读取日期精确匹配的最新 `ready` 快照；收盘任务先独立提交快照，再尝试估值，即使行情暂缺导致绩效失败，历史账本证据仍会保留。
- 复盘工作台新增“冻结今日账本”、绩效日期选择、快照代次和账户/持仓/批次数量，支持在补齐历史行情或账本后安全重建指定日期。
- 已通过 PostgreSQL `0051 -> 0052` 迁移、空库往返、全量后端、346 项前端测试、mypy、Ruff、TypeScript、ESLint 和生产构建。Chrome 真实验收确认重复冻结保持第 1 代、快照覆盖摘要正确、桌面和 390px 移动端无横向溢出、应用无错误或警告；临时用户、组合和快照均已清理。旧数据不伪造历史快照，需从上线日起连续积累。

## 2026-07-18：组合 TWR、政策基准与水下回撤

- 投资政策经迁移 `0051` 增加可选绩效基准，冻结永久 `instrument_id` 及当时的市场/代码快照；新政策必须同时填写市场和代码、命中当前有效证券主数据，并且基准市场属于政策允许市场。
- 新增 `twr-benchmark-drawdown-v1` 区间分析：只纳入 `ready` 日度绩效，用日现金流调整收益几何链接 TWR，计算年化收益、年化波动、最大/当前回撤、基准收益、相对净值超额收益、跟踪误差和信息比率。
- 基准日收益使用正式日线相邻收盘，不跨缺失日期拼接；未配置基准、行情缺失、旧绩效被排除或相邻权益不连续都会形成 `partial` 和明确 findings，不做前值填充或静默降级。
- 复盘绩效工作台新增近 1 月、3 月、今年、1 年和全部区间切换，以及 ECharts 组合/基准曲线和独立水下回撤；指标、图形、日度账本和归因保持同一组合范围。
- 已通过 PostgreSQL `0050 -> 0051` 迁移、服务/API/前端回归及 Chrome 真实纵向验收。桌面和 390px 移动端均可阅读，区间切换有效，新标签页应用日志为零错误/零警告；临时用户、组合、政策、绩效、基准行情和证券主数据已清理。

## 2026-07-18：持仓批次、FIFO 成本基础与跨日策略归因

- 新增 `PositionLot` 与 `TradeLotAllocation` 单一事实账本：买入成交按订单冻结的归属权重建立含费用成本批次，卖出成交按 `position-lot-fifo-v1` 核销数量、成本、卖出费用和实现盈亏；汇总 `Position.average_cost` 从剩余批次成本重新计算。
- 策略信号会冻结策略版本与运行来源；多策略再平衡会把每个目标持仓的袖套贡献比例冻结到 `OrderPlan.ownership_allocation`，成交后拆成独立策略批次。手工或无法证明来源的持仓保持明确的未分配来源，不猜测策略身份。
- 迁移 `0050` 为已有永久身份持仓按当前数量和平均成本建立 `unassigned_import` 批次；运行时遇到迁移前无永久身份的旧持仓，会在首笔卖出前原子补齐身份和未分配批次。
- 日度绩效升级为 `close-to-close-lot-ledger-v2`：用当日开/平批次现金和期初/期末数量，把存量持仓收益跨日归属到策略版本或明确来源；输入血缘新增批次与分配记录 ID。该 FIFO 投资归因口径不冒充券商或税务成本法。
- 交易“账户与持仓”工作区新增持仓归属与成本批次表，绩效页新增策略与持仓来源归因表；后端提供组合批次查询 API。
- 已通过真实 PostgreSQL 迁移、模拟成交、自动绩效重建和 Chrome 桌面/移动端完整链路验收：费用计入批次成本，来源归因与账本一致，窄屏表格可横向阅读；验收产生的临时用户、交易、绩效和行情数据已清理。

## 2026-07-18：可对账的自动日度绩效

- 新增 `close-to-close-ledger-v1` 日度绩效重建：从当日账户现金、当前持仓、成交现金流水、外部资金流水、前收盘和当日正式收盘反推期初/期末权益，并强制核对成交净现金、现金流水和逐证券盈亏恒等式。
- `PerformanceDaily` 经 `20260718_0049` 增加状态、模型版本、输入哈希、重建代次、更新时间和数据血缘；相同输入幂等复用，修订行情或账本后递增代次，不再无证据覆盖。
- 归因保存逐证券期初/期末数量、价格、成交、费用和净盈亏，并把当日成交贡献归到订单计划来源；存量持仓尚无策略 lot 归属时明确保留为 `unassigned_holdings`，不伪造策略收益。
- 新增当日重建 API、复盘中心操作入口、标的归因表和账本就绪状态。Celery Beat 每日 20:30 尝试为活动组合重建；行情、现金、成交或持仓不完整时跳过并记录原因，不生成降级绩效。

## 2026-07-18：目标风险与流动性硬门禁

- 新增 `20260718_0048` 迁移：风险预算加入协方差门禁、年化波动率、单日 VaR 比例、HHI、流动性回看窗口、成交量参与率和最大退出天数；历史预算默认不自动开启，新建预算默认开启，避免升级时无证据地锁死旧流程。
- `RiskSnapshot` 可绑定 `target_portfolio_id`。模型价格矩阵覆盖当前持仓与目标证券全集，因此现金组合首次建仓和新增证券也能用同一冻结协方差投影当前/目标风险。
- 再平衡建议只接受与目标版本、账户现金、持仓和当日状态一致的 `ready` 快照；冻结快照 ID、输入哈希、模型版本和当前/目标风险指标，批准与转单时再次检查最新快照和账户状态。
- 每条调仓腿冻结预算窗口内日线 ID、平均日成交量、参与率、日容量和持仓退出天数。样本不足、零成交量或退出天数越界会直接阻断建议。
- 再平衡工作台新增目标风险快照入口、风险预算参数和风险/流动性证据展示，使“保存目标 → 生成风险证据 → 计算建议 → 审批”的日常链路可在同一页面完成。

## 2026-07-18：IBKR 只读 connector、影子运行与有限实盘准入门

- 新增具体的 IBKR Client Portal connector agent，以账户白名单和独立 Bearer token 读取 ledger、近实时持仓与证券定义；可选在已认证 brokerage session 中读取活动订单和最近 1–7 日成交。股票范围、市场、币种、空头、响应类型、大小和 schema 均 fail-closed。
- 快照新增现金、持仓、订单、成交四领域 `coverage`；对账不会把未读取的订单/成交误当作空，但部分覆盖不能形成真实准入证据。
- 新增 `BrokerShadowObservation`、`BrokerLiveAdmission` 与 `20260718_0047` 迁移。具备 `shadow_mode` 的非模拟绑定在对账后自动记录观察，正式市场日历按每个交易日最后观察检查至少 20 日。
- 管理员可批准和吊销版本化 L2 账户准入，冻结 production 账户、策略版本、标的、市场、单笔/单日金额、IANA 时区时段、批准依据和到期时间；订单真实提交每次重验全部边界及最新完整快照。
- 设置中心新增“影子运行与有限实盘准入”工作流，只在证据完备且没有活动准入时显示批准表单；只读角色可查看证据，吊销需要显式原因。
- 新增非 root/只读的 `ibkr-connector` 镜像目标和 development `ibkr` profile，端口仅绑定本机且不注入数据库、JWT 或主密钥；运行手册覆盖 Gateway/2FA、paper 先行、20 日证据和故障处置。当前 agent 不包含下单 endpoint，真实 IBKR 写入 adapter 仍需独立评审和现场证据。

## 2026-07-18：券商凭证信封加密与轮换

- 引入 `cryptography` AESGCM，并新增每凭证随机 256-bit 数据密钥的 `envelope-aes256-gcm-v1`。payload 与数据密钥使用独立 96-bit nonce，`connection_id + key_name` 作为附加认证数据，交换连接、字段或篡改密文都会失败。
- 新增 `20260718_0046` 迁移，为 `BrokerCredential` 增加加密版本、主密钥版本、凭证版本、值轮换、主密钥重包裹和最近使用时间；既有外部 vault 引用显式保留为 `external-ref-v0`。
- 新增按用户连接隔离的凭证元数据、加密保存/同名轮换、主密钥重包裹和吊销 API。响应与审计不包含明文或 envelope；吊销会清除密文与末四位掩码，admin/trader 才能执行写动作。
- 配置支持 1–3 个互不重复的 URL-safe Base64 主密钥和 current key ID。production 实盘缺少密钥环时启动校验失败；Compose 只向 API 与 Broker Worker 注入密钥，Research Worker/Scheduler、Broker Scheduler 与 Web 均不持有。
- “设置 → 交易接入”增加凭证管理对话框，支持掩码/版本查看、加密保存、轮换、应用当前主密钥和二次确认吊销；秘密输入在请求结束后立即清空，只读角色不显示写操作。
- 新增密码学完整性、AAD 隔离、重包裹、配置、迁移、生命周期、用户/角色隔离、API client 和 UI 交互测试，并新增完整密钥轮换与失钥处置运行手册。

## 2026-07-18：组合协方差风险快照

- 引入 PyPortfolioOpt 1.6，并以窄适配器固定 `pypfopt-ledoit-wolf-v1`：使用 Ledoit–Wolf 收缩协方差，计算年化波动率、单日 95% VaR / ES、风险资产 HHI、单资产波动率、方差贡献以及协方差/相关系数矩阵。
- 新增 `RiskSnapshot` 与 `20260718_0045` 迁移。快照不可变保存窗口、最小/实际观测数、模型版本、输入哈希、持仓估值、指标、贡献、矩阵、质量发现和数据血缘；同输入幂等复用，并以唯一约束和 savepoint 处理并发重复生成。
- 应用服务只允许生成当日当前持仓快照，按永久 `instrument_id` 聚合账户持仓，拒绝跨币种、缺失身份、非正权益、杠杆权重和观测不足。日线按 `created_at`、复权因子按 `known_at` 截止到当日，避免把事后数据带入风险输入。
- 复权因子缺失或非正时保留原始价格审阅结果，共同窗口超过 7 个自然日或存在相关开放质量问题时同样进入 `review`；所有降级都保存可读发现项，不能用于自动风险门禁。跨市场样本先在完整候选窗口求共同交易日，再截取回看长度，避免不同节假日无谓损失观测。
- 新增 `POST/GET /api/v1/risk/snapshots`，交易 overview 聚合最近快照；风险工作区可生成当日快照并查看权益、波动率、VaR、ES、HHI、主要方差贡献、模型边界、哈希和数据警告。
- 数值适配器、服务/API、用户隔离、审计、幂等、降级和迁移往返均新增自动化覆盖；前端组件测试、ESLint 和 TypeScript 检查通过。development 数据库已升级到 0045，Chrome 验证空态、生成动作和错误恢复；行情缺失提示由内部 UUID 修正为可操作的 `市场/代码 + 同步动作`。

## 2026-07-18：目标组合与再平衡首条可用主链

- 新增版本化 `TargetPortfolio` / `TargetPosition`，目标证券在保存时解析为永久 `instrument_id`；证券权重与现金权重必须合计 100%，同名目标每次保存形成不可变新版本。
- 新增 `RebalanceProposal` / `RebalanceLeg`，按账户真实现金、当前持仓、目标权重、目标日价格、最小调仓阈值和最小交易单位计算买卖建议，并处理可卖数量、现金储备、缺失价格与建议过期。
- 相同输入在有效期内幂等复用；建议过期后允许以递增 `generation` 重新计算。批准使用 `review_version` 数据库条件更新防止并发覆盖，需关注项必须填写说明。
- 已批准建议可批量转换为现有 `OrderPlan` 草稿，继续沿用逐笔预检查、人工确认与模拟执行；建议腿和订单草稿保持同一永久证券身份，批准和转单写入审计日志。
- 交易中心新增“目标与再平衡”工作区，可从当前账户一键载入持仓与现金权重，保存目标版本，查看调仓前后权重、建议数量、预计金额、换手、阻断原因和有效期，并批准后进入交易计划。
- 新增 `20260718_0030` 迁移、服务/API/前端回归测试，并完成 development PostgreSQL 与真实浏览器纵向验收：10 万元账户将 `600000.SS` 从 1.05% 调至 5%，生成买入 300 股、预计 3,150 元的订单草稿；数据库确认建议腿与草稿使用同一 `instrument_id`，浏览器刷新无运行告警。

## 2026-07-18：版本化投资政策与未完成计划门禁

- 新增版本化 `InvestmentPolicy`，明确允许市场、现金上下限、单一证券上限、单次换手上限和最小调仓权重；新建模拟账本自带适合个人中低频使用的默认政策，后续修改形成新版本并保留旧版本。
- 目标组合保存时绑定当时生效的政策版本，服务端和前端共同检查市场、现金与单票权重；再平衡输入快照冻结政策证据，建议计算继续检查最小调仓和换手上限。
- 建议计算把组合全部未完成交易计划纳入输入快照并保守阻断，避免重复草稿或未决买卖占用现金时继续生成第二套建议；批准到转单之间若出现新计划，转换阶段再次检查并拒绝过时建议。
- 政策新版本生效后，绑定旧政策的活动目标标记为 `policy_outdated`，未转换建议标记为 `superseded`；同名目标新版本会取代旧目标及其未转换建议，批准和转单阶段再次核对目标/政策状态。
- 交易中心“目标与再平衡”新增政策卡片和版本编辑，显示允许市场、现金范围、单票、换手与最小调仓边界；旧目标明确提示未绑定政策。
- 新增 `20260718_0031` 迁移、政策 API、审计和约束回归测试。development 真实浏览器验证政策 v1 生效、目标 v2 绑定政策，并因已有 300 股待预检查计划正确阻断重复建议；政策 v2 生效后页面即时禁用旧目标计算并把旧建议标为已失效，数据库证据与页面一致，刷新无运行告警。
- 再平衡工作台支持对 `calculated`、`review`、`blocked` 和尚未转单的 `approved` 建议明确拒绝；拒绝必须填写审查说明，服务端用 `review_version` 条件更新防止并发覆盖，并保存拒绝原因、时间和审计日志。新增 `20260718_0032` 迁移及服务/API/前端回归测试；development 浏览器与 PostgreSQL 已验证阻断建议可拒绝、版本递增且刷新后证据完整。
- 投资政策新增分市场交易成本参数，覆盖佣金基点、最低佣金、买卖税费和保守滑点；再平衡逐腿保存参考价、估算成交价、费用、滑点和净现金影响，建议现金门禁改为使用买入总支出与卖出净回款。
- 新增 `20260718_0033` 迁移；为避免历史政策语义被静默改写，旧政策回填零成本，用户可在工作台一键恢复经 2026-07-18 一手市场资料核验的 CN/HK/US 启动估算并保存新政策版本。development 浏览器验证政策 v3、目标 v4 和 3,150 元建议：费用 5.0315 元、滑点 1.5750 元、估算成交价 10.5053 元、净现金变化 -3,156.6065 元，PostgreSQL 证据一致且无运行告警。
- 再平衡估值优先使用目标日及以前的正式日线收盘事实，仅在缺少日线时回退到持仓最新价并强制进入 `review`；每条建议腿冻结估值来源、交易日历、适用 `MarketRule` 版本和涨跌停边界证据。缺少日历、目标日休市、价格来源无日期或参考价位于当前方向涨跌停边界均要求人工说明，规则明确 `trading_enabled=false` 时直接阻断。
- 新增 `20260718_0034` 迁移和交易日历/涨跌停回归测试。development 浏览器验证目标 v4 因仅有无日期持仓价及缺少 2026-07-18 交易日历进入“需关注”，页面展示 `CN_A_T_PLUS_1` 规则证据；PostgreSQL 保存的 `execution_constraints` 与页面一致且无运行告警。
- 新增版本化 `RiskBudget`，按市场定义确定性压力冲击，并设置组合压力损失和单票压力贡献上限。新建组合自动获得默认预算；预算新版本生效会使旧活动目标进入 `risk_outdated`、未转单建议进入 `superseded`，避免旧风险边界继续执行。
- 目标组合保存时绑定风险预算版本并在服务端检查各市场冲击、组合压力损失和逐票压力贡献；再平衡建议同时冻结当前/目标压力损失与最大单票贡献，批准和转单阶段再次确认预算仍然生效。工作台支持查看、恢复默认情景和保存预算新版本。
- 新增 `20260718_0035` 迁移、预算 API、审计与风险门禁回归测试。development 浏览器与 PostgreSQL 纵向验收确认预算 v1 生效后目标 v4 自动失效，目标 v5 绑定预算并生成当前压力 0.21%、目标压力 1.00%、最大单票贡献 1.00% 的建议，页面与数据库证据一致。
- 新增订单级现金/可卖数量预占：订单提交时在账户/持仓行锁内扣减 `available_cash` 或 `available_quantity`，订单保存预占金额、数量、状态与时间；成交前先释放预占再按真实成交入账，避免重复扣减。第二笔订单不能使用第一笔活动订单已经占用的资源。
- 新增 simulated 撤单服务与 `POST /api/v1/orders/{order_id}/cancel`；撤单要求原因，原子释放预占并同步订单/计划状态与审计日志。执行页展示活动预占，并通过确认对话框完成撤单。
- 再平衡从“所有未完成计划一律阻断”升级为可证明净额：已提交且预占活动的订单会计入预计持仓，建议快照冻结订单和预占状态；未提交草稿或旧版无预占订单继续阻断，批准到转单之间任何订单状态变化都会要求重算。
- 新增 `20260718_0036` 迁移和订单/再平衡/前端回归测试。development 浏览器验证 300 股买单提交后预占 3,150 元、撤单后可用现金从 95,800 元恢复到 98,950 元；另以 100 股活动买单验证再平衡从 300 股降为 200 股，并展示“活动订单净额：待买 100 / 待卖 0”，数据库和审计证据一致且浏览器无告警。
- 新增批准前建议调整：逐腿永久保存算法原始数量、状态和原因，用户只能按整手下调或以 0 跳过；每次调整生成不可变 `RebalanceAdjustment` 版本并递增 `review_version`，记录操作者、原因和前后证据。
- 调整后使用建议生成时冻结的政策成本重新计算毛金额、费用、滑点、净现金变化和换手，并重跑现金容量门禁；恢复算法原值也保留新版本。工作台提供逐腿数量输入、快捷跳过、独立调整原因和历史记录，批准说明继续作为独立治理证据。
- 新增 `20260718_0037` 迁移及服务/API/前端回归测试，覆盖越权放大、非整手、现金不足、恢复原值、版本审计和订单草稿使用调整后数量。development 浏览器以 300 股算法建议下调至 200 股，确认预计买入从 3,150 元降至 2,100 元、费用/滑点/净现金/换手同步重算，页面保留 v1 调整历史；PostgreSQL 原始数量、当前数量、汇总、调整事件和审计日志一致，本轮浏览器无告警。
- 新增多策略资金袖套目标：现金与各袖套资金合计为 100%，每个袖套内部证券权重独立归一；组合层按 `sleeve_weight × instrument_weight` 合并永久证券身份，重叠证券形成单一目标持仓但保留逐策略贡献。
- 新增 `TargetStrategyContribution` 与 `20260718_0038` 迁移，保存策略、版本、可选来源运行、袖套资金、袖套内权重和最终贡献；组合快照冻结全部 sleeves 与 overlap，合并结果继续执行投资政策、集中度和压力预算门禁。
- 工作台新增“多策略资金袖套”目标来源、动态策略版本选择、袖套/证券编辑、双层 100% 校验和目标贡献展示。development 浏览器用均值反转与简单动量各 15% 合并同一证券为 30% 目标；PostgreSQL 保存两条 15% 贡献、一个 overlap 与组合审计，页面无应用告警。
- 新增 `POST /api/v1/rebalance/proposals/batch-approve` 原子批量审批：1–20 条建议逐项携带 `review_version` 和批准说明，固定顺序加锁并复用单条审批门禁；任一版本冲突或失效会回滚整批，成功项仍分别保存批准审计。
- 工作台在同一组合存在两条以上待审建议时显示批量审批队列，支持逐项勾选和独立说明。API 回归测试先用错误版本确认两条建议均未变化，再正确批准两条；development 浏览器真实批准两条 `review` 建议，PostgreSQL 确认两条均为 v1 且说明/审计独立，页面无应用告警。
- 新增 `20260718_0039` 迁移，把成本模型从再平衡建议贯通至 `OrderPlan` 和 `Trade`。订单计划冻结模型版本、分市场参数、预计成交价/毛金额、佣金、税费、汇总费用、滑点和净现金影响；再平衡转单继承原建议快照，手工计划使用创建时活动政策。
- 买单资源预占改为预计总现金支出，避免只预占参考价本金而遗漏执行偏差和费用。simulated 成交按冻结模型形成不利成交价，佣金/税费按成交毛金额计提，分别保存参考价、成交价、毛金额、成本拆分和净现金影响；现金流水直接使用净现金事实，滑点不重复扣减。
- 交易计划、成交记录和单笔复盘已展示成本估算或实际拆分；服务、API、再平衡转换、迁移和前端回归测试覆盖成本冻结、全额预占、买卖成交与账本一致性。
- development 浏览器以 100 股、参考价 10.50 元完成真实纵向验收：计划预计成交价 10.5053 元、佣金 5 元、税费 0.0105 元、滑点 0.53 元、总现金预占 1,055.5405 元；模拟成交后 PostgreSQL 的成交毛金额 1,050.53 元、净现金 -1,055.5405 元与现金流水、审计日志完全一致，页面显示成本拆分且浏览器无 warning/error。
- 新增 `20260718_0040` 迁移和 simulated 部分成交协议。`Order` 保存累计成交数量、剩余数量和成交量加权均价；订单与计划新增 `partially_filled` 主链状态，模拟成交请求可指定本次数量并拒绝超出剩余数量。
- 部分买单只释放并消耗本次成交对应的现金，部分卖单只消耗本次数量对应的可卖预占；未成交资源保持活动，最后一笔成交或撤销余量时才释放。多笔成交执行号按累计数量唯一，佣金/税费按订单累计成本差额分配，避免最低佣金因拆单重复计提。
- 执行页新增成交进度、剩余数量和部分成交确认对话框。development 浏览器用 100 股订单完成 40/60 两段成交：首笔后显示 `40 / 100`、剩余 60、现金预占 630.3243 元；第二笔后订单和计划完成、预占归零。PostgreSQL 两笔净现金合计 -1,055.5405 元，等于计划总支出和现金流水合计，两条审计分别保存剩余 60/0，浏览器无 warning/error。
- 新增 `20260718_0041` 迁移与 `InstrumentTradingStatus` point-in-time 事实。订单批准在预占和券商调用前重新检查证券上市期、当日交易日历、当前交易时段、适用市场规则和最新可知停复牌状态；production 非 simulated 路径缺失日历或停复牌证据时 fail-closed。
- `Order` 新增不可变 `submission_market_snapshot` 和 `submission_checked_at`；执行页展示“已复核 · 正常交易/已复牌/状态未知”及复核时间，历史订单明确标识未复核。停牌阻断会回滚计划批准、订单创建和资源预占，并在回滚后独立持久化市场检查与提交阻断审计，避免失败证据被业务事务吞掉。
- development 浏览器以 `600000.SS` 完成“预检查 -> 注入停牌事实 -> 批准被阻断”验收：页面保留 `risk_checked`，订单数和预占均为 0，PostgreSQL 同时存在 `orders.market_state_check` 与 `orders.submit_blocked`；随后写入复牌事实并清理验收计划。执行页对滚动升级期间缺少新快照字段的旧响应增加容错，最终刷新无新的 warning/error。
- 新增 `20260718_0042` 迁移，paper 订单保存 `environment`、`broker_order_id`、`broker_status` 和最后事件时间；`BrokerOrderEvent` 以外部 event ID 和 payload hash 防止同 ID 篡改，以 execution ID 防止重复成交，并要求累计成交量连续后才推进账本。
- 券商部分/全部成交使用回报里的实际成交价、佣金和税费，原子更新 `Trade`、现金流水、持仓、订单进度和剩余预占；撤单或拒单只以券商回报释放 paper 资源。服务/API 测试覆盖 40/60 分笔成交、重复事件重放不重复入账和实际费用现金一致性。
- 新增 `ReconciliationRun` / `ReconciliationIssue` 和券商快照对账 API，覆盖现金、可用现金、持仓、可卖数量及活动订单。重大差异自动创建组合级 `reconciliation_block` 并进入提交安全门，下一次完整快照通过后自动解除；API 回归验证对账记录、差异和安全开关均可追溯。
- development PostgreSQL 升级到 0042，真实风险页验证“对账差异阻断”的中文名称、原因和启用状态可见，验收后恢复为关闭；页面刷新没有新的 warning/error。
- 新增 `20260718_0043` 迁移和 `cancel_pending` 状态。simulated 撤单保持立即完成；paper/实盘只保存撤单请求时间、原因和券商请求号，不提前释放资源。券商回报服务允许撤单在途期间继续部分/全部成交，最终 `canceled` 或适用拒单回报才释放剩余预占。
- Paper adapter 增加标准撤单请求/结果合约；执行页为外部订单提供“请求撤单”，明确提示撤单在途仍可能成交，进入确认中后不再重复显示按钮。服务回归覆盖“请求撤单 -> 又成交 40 股 -> 券商撤销剩余 60 股”的竞态。
- 新增无用户登录态的券商回调入口，使用时间戳、完整路径和原始 body 的 HMAC-SHA256 验签，默认 300 秒重放时间窗；验签后继续执行订单归属、event ID/payload hash 和 execution ID 幂等。无效签名返回 401，生产实盘缺少至少 32 位密钥时配置启动失败。
- development PostgreSQL 升级到 0043，真实执行页显示 `撤单确认中`、券商订单号、`cancel_pending` 和 1,055.54 元活动预占；注入最终券商撤单回报后状态变为已撤销、预占释放，浏览器无新增 warning/error。
- 新增 `20260718_0044` 迁移与 `BrokerAccountBinding`，显式保存券商连接、内部组合账户和外部账户号映射，以及快照最大年龄、对账间隔、最近结果和下次调度时间。账户快照采用与订单事件相同的 HMAC-SHA256 传输认证，接收后立即执行现金、持仓和活动订单对账。
- Compose 新增独立 `broker-worker`、`broker-scheduler` 和 `broker` 队列；到期绑定缺少或持有过期快照时生成正式失败运行并自动阻断订单提交。多账户安全开关按组合、券商和环境聚合，必须全部启用绑定通过后才能解除，单账户通过不会覆盖其它账户异常。
- 交易执行页新增“账户同步与对账”运行表，展示脱敏外部账户、快照时点、最近/下次对账和可操作错误；迁移、服务、API、HMAC、Compose、类型和组件测试覆盖账户绑定闭环。
- development PostgreSQL 升级到 0044，Broker Worker/Scheduler 启动健康并收到定向 ping。真实 Chrome 依次验证“缺少快照 → 对账差异阻断 → 一致快照通过 → 安全开关自动恢复”，同时修复了明细已阻断但顶部仍显示“安全门正常”的误导状态；最终交易台显示脱敏账户、运行中、最近对账与下次检查，浏览器仅有 development 信息日志，无 warning/error。
- 风险页新增券商对账差异处置工作流：admin/trader 可记录 `resolved` / `ignored` 结论、说明和审计；处置后安全门仍保持阻断，只有后续完整快照通过才恢复。真实 Chrome 验证了 viewer 权限拒绝、trader 成功处置、说明留存以及完整快照恢复闭环。
- 券商订单和账户快照新增 connection-scoped Webhook 密钥选择，支持当前/上一把密钥的无中断轮换；production 拒绝旧全局订单回调。Compose API 补齐密钥 JSON、兼容 secret 和时间窗透传，配置、HMAC、订单回调、账户快照与 Compose 回归覆盖上一把密钥仍可用、无关密钥拒绝和生产准入失败关闭。
- 券商回报新增订单行锁、乱序持久化和自动重放：累计成交领先的事件进入 `pending`，缺失前序到达后按累计量顺序应用；补齐后仍与终态冲突的事件进入 `failed`，自动启用 `broker_event_block` 并阻断相同执行范围的新提交。完整账户对账通过后才解除该开关，风险页显示“券商回报异常阻断”而不是内部枚举。
- 新增独立券商 connector 主动补拉边界。声明 `account_snapshot_pull` 的连接由 Broker Worker 使用 connection-scoped HTTPS endpoint 和脱敏 Bearer token 请求标准化账户快照；URL 编码外部账户号，只接受 JSON、受控超时和 4 MiB 上限。地址/token 缺失、不可达或 schema 错误形成 `broker_snapshot_pull_failed` 并阻断，不回退陈旧推送快照；配置、协议客户端、Worker 服务和 Compose 回归均已覆盖。
- 账户快照新增 `execution_window_start` 与完整 `executions` 账单窗口，按 execution ID 对内部 `Trade` 核对缺失/未知成交、外部订单号、数量、成交价、佣金、税费和币种；不允许有成交而无窗口、反向窗口或重复 execution ID。回归先用 3 元券商佣金对比内部 2 元触发 `execution_commission_mismatch` 与安全阻断，再以完整一致账单验证恢复。
- 新增 test/staging 专用 `FaultInjectingBrokerAdapter`，可确定性注入 submit/cancel/snapshot 的 side effect 前后故障，production 构造直接拒绝。回归验证请求前失败不产生券商订单，请求后响应丢失再用相同 client order ID 恢复仍只有一单；kill switch 在调用 PaperBroker 和扣减可用现金前阻断。

## 2026-07-18：交易主链固化永久证券身份

- `OrderPlan`、`Order`、`Trade` 和 `Position` 新增 `instrument_id`；创建交易意图必须解析当前有效证券主数据，未知或过期代码在进入风控前即被拒绝。
- 订单提交和成交沿用草稿解析出的同一永久标识，券商 adapter 同时接收 `instrument_id` 与当时的 market/symbol 边界代码；成交不再重新猜测证券身份。
- 持仓唯一键改为 `account_id + instrument_id`。证券代码变更后，新成交会更新同一持仓并刷新展示代码，不会因 ticker 变化创建第二笔持仓；兼容期旧空身份持仓会在首次成交时安全补绑。
- 新增 `20260718_0029` 迁移，按 ticker 有效期并沿计划、订单、成交关系回填交易主链；SQLite 往返与 development PostgreSQL 升级通过。
- 新建模拟账本现在原子创建默认 `cash_check` 风控规则，首次使用即可完成“交易意图 -> 预检查 -> 人工批准 -> 模拟成交 -> 持仓”的闭环。
- Chrome 真实完成 100 股 `600000.SS` 模拟交易；数据库核对草稿、订单、成交和持仓均指向 `e29ea360-…`，页面显示现金、持仓和暴露同步更新，浏览器控制台无 warning/error。
- 完整验证通过：后端 Ruff、mypy（153 个源码文件）和全量 pytest；前端 ESLint、TypeScript、47 个文件共 324 项 Vitest、production build 与 `git diff --check`。

## 2026-07-18：公司行动同步与复权因子版本化

- 新增 `cn_a_corporate_actions` 核心数据集，TuShare `dividend` adapter 标准化分红、送股、转增、公告日、除权除息日、登记日和派付日；A 股初始化和数据工作台可按证券立即同步。
- 公司行动以稳定 `source_event_id + source_hash` 追加不可变修订，写入前按事件日期解析永久 `instrument_id`；同一来源版本重放保持幂等，不覆盖旧公告。
- 新增公司行动质量检查：重复来源版本、派付日早于除权除息日、缺失经济条款和负数条款写入可操作的 `DataQualityIssue`。
- 复权因子从按 `market + symbol + trade_date` 覆盖更新改为按 provider 和 `source_hash` 追加版本，保存 `known_at` / `ingested_at`；上游未给出可知时间时使用实际入库时间，避免事后修订回灌历史。
- 新增 point-in-time `GET /api/v1/market-data/adjustment-factors`，可按 `known_at_lte` 和 provider 查询每个交易日当时最新版本。
- 新增 `20260718_0028` 迁移，历史复权因子回填来源 hash 和时间字段；SQLite 往返与 development PostgreSQL 升级均通过。
- 数据工作台仅为公司行动展示 TuShare 和必填证券代码，不再展示不会传入任务的日期区间；Chrome 复验主源、执行数据源和参数表单一致，浏览器控制台无 warning/error。前端 ESLint、TypeScript、47 个文件共 324 项 Vitest、production build 与 `git diff --check` 通过。

## 2026-07-18：研究快照固化永久证券身份

- Python 研究沙箱协议升级到 v3；冻结 snapshot 新增 `instrument_ids_by_symbol`，每条日 K 同时保存 `instrument_id`，正式 `ResearchRun.universe` 与 dataset manifest 也保存同一映射。
- 研究行情加载先按回测起止日解析 ticker 对应的永久证券，再以 `instrument_id` 聚合区间行情；证券在区间内变更代码时，策略使用一个请求代码即可连续读取变更前后的日 K。
- 同一研究标的在冻结区间出现多个永久标识时直接拒绝运行并要求修复主数据，不静默拼接不同证券。
- dataset manifest schema 升级到 v3，标的覆盖信息逐项显示永久标识；身份映射参与 `dataset_snapshot_hash`，代码映射变化会形成不同的可复现输入。
- 新增跨 ticker 变更行情连续性和真实研究制品回归，验证 snapshot、manifest、正式 universe 和逐行行情使用同一 `instrument_id`。
- development PostgreSQL 已升级到 `20260718_0027`；真实异步运行 `f51cc805` 生成 7 个制品，Chrome 核验 protocol/schema v3、`600000.SS -> e29ea360-…` 身份映射、覆盖信息和正式 universe 一致，浏览器控制台无 warning/error。

## 2026-07-18：核心市场数据关联永久证券标识

- 日 K、复权因子和基础财务记录新增可索引、可回填的 `instrument_id` 外键；写入时先按交易日或报告期解析当时有效 ticker，再同时保留来源 `market + symbol` 作为边界证据。
- A 股证券同步把 `list_date` 写入 `Instrument.listed_on`，ticker identifier 从真实上市日生效；`CN` 作为系统主数据规范编码，provider 使用的 `CN_A` 继续作为解析别名，不再因此创建重复证券。
- 历史证券解析对 `CN` / `CN_A` 执行“精确市场优先、兼容别名后备”，并继续遵守 identifier 有效期与 `known_at` 截止时间。
- 新增 `20260718_0027` 迁移，为三张核心事实表补列、外键和索引，并按证券代码有效期无歧义回填；无法可靠解析的旧记录保持 `NULL`，不做猜测性绑定。
- A 股主数据、复权和财务同步以及 CSV 日 K 导入均增加真实关联回归；迁移链、Ruff、mypy 和定向 pytest 通过。

## 2026-07-18：永久证券标识与公司行动版本骨架

- 明确现有 `Instrument.id` 为不随 ticker 变化的永久内部标识；`Instrument` 新增上市/退市日期，新增 `InstrumentIdentifier` 保存 ticker、provider symbol、ISIN、CUSIP、SEDOL、FIGI 等标识的有效期、已知时间和入库时间。
- 新增 `change_instrument_ticker` 领域服务：代码变更时关闭旧 ticker 有效期、追加新版本并保留同一 instrument_id；A 股证券主数据同步会为当前代码幂等补建来源 identifier。
- 新增不可变 `CorporateAction` 来源版本，按 instrument、provider、source event 和 source hash 保存分红、送配、拆并股、代码变更与退市事件；查询按 `known_at` 折叠为历史时点最新修订。
- 证券查询新增 `as_of` / `known_at_lte` 历史代码解析，证券搜索可命中旧代码，画像会跨代码历史聚合行情，并提供 identifier 与 corporate action 端点。
- 新增 `20260718_0026` 迁移，现有证券自动回填 canonical ticker；迁移往返、历史代码、别名搜索、公司行动两次修订和 A 股同步回归通过。
- 证券画像新增“证券身份与代码历史”和“公司行动”证据区。development 真实创建 `600000.SS` 身份与现金分红版本，Chrome 验证永久 ID、有效期、条款和来源可见，控制台无 warning/error。

## 2026-07-18：日线决策与成交时序防未来函数

- Python 日线研究引擎新增 `daily-open-decision-v1` 执行语义。`before_trading_start` 只能看到上一交易日收盘状态；`open`、`every_bar` 和 `handle_data` 的 `history` 不包含当日日线，`current_data` 只暴露当日开盘已知状态。
- 开盘阶段的 `high/low/close/last_price` 映射为当日 `open`，`volume/amount` 为 0，策略无法从日 K 快照读取尚未发生的当日最高、最低、收盘和成交量。
- 盘前委托在当日开盘成交；开盘与 `handle_data` 委托按当日开盘成交；`close` 和 `after_trading_end` 委托排队到下一交易日开盘，回测末日没有下一交易日时不伪造成交。
- 收盘阶段才把当日完整 OHLCV 纳入 `history` 和净值计算。执行语义版本参与 `environment_hash`，并写入 dataset manifest，防止不同时序模型的结果被当作同一运行环境。
- 新增三项失败先行测试，以开收盘显著不同的行情验证无当日收盘泄漏、收盘信号次日成交和盘前信号当日开盘成交；既有 JoinQuant 风格生命周期、调度、成本、指标与沙箱契约回归通过。
- 后端全量 pytest、Ruff、mypy（151 个源码文件）和 `git diff --check` 通过；development 真实异步运行 `46ebf3d7` 生成 7 个制品，快照清单包含 `daily-open-decision-v1`、开盘历史边界和次日开盘成交规则，浏览器无 warning/error。

## 2026-07-18：通用数据项三时态与不可变修订

- `DataItemRecord` 新增 `effective_at`、`known_at`、`ingested_at`，分别表示业务生效、市场可知和系统入库；保留 `observed_at` 作为兼容字段，不再把采集时间冒充市场可知时间。
- 通用 adapter 集中解析 `period_end`、`trade_date`、`announcement_date`、`published_at` 等常见字段；仅有日期的公告按 Asia/Shanghai 当日收盘后处理，无法确定披露时间时采用保守回退。
- 唯一约束升级为 `data_item_code + provider_code + key_hash + source_hash`。相同主键的不同来源版本追加保存，同一来源版本幂等重放不产生重复记录。
- Python 研究协议和 dataset snapshot/manifest 升级到 v2；运行时只暴露决策时点前已经生效且已经可知的数据，并按 provider 与业务主键折叠为当时最新修订。manifest 记录原始版本数、逻辑记录数、时间覆盖和三时态查询规则。
- 新增 `20260718_0025` 迁移和时间点回归测试，覆盖首次披露、事后修订、幂等重放，以及不同决策日只能读取当时已知版本。
- 数据中心将标准化版本证据与主数据源配置解耦；即使当前主源未配置，也能查看历史修订及三类时间。development 真实写入两次利润表修订，Chrome 验证两个版本、三类时间、数据项切换恢复和零控制台错误。
- 完整验证通过：后端 Ruff、mypy（151 个源码文件）和全量 pytest；前端 ESLint、TypeScript、46 个文件共 321 项 Vitest 与 Next.js production build；CLI、Compose 配置、UI 结构扫描和 `git diff --check` 均通过。

## 2026-07-18：生产镜像与强隔离现场演练

- production API 镜像切换到 UID 10001，Web 镜像切换到 node 用户；部署层为二者启用只读根文件系统和仅限运行缓存的 tmpfs。
- 本机构建并实际启动 production API/Web 镜像：API 在非 root、只读根和只读制品卷下连接真实 PostgreSQL、Redis，四项健康探针均为 `OK`；Web 在非 root、只读根下正常响应。
- Sandbox Gateway 镜像改为明确安装轻量 `docker-cli`，修复 Debian `docker.io` 未包含 CLI 导致 `/ready` 返回 503 的现场问题。
- Gateway 创建研究容器时补充 `--interactive`，修复 stdin 快照未传入研究容器导致协议收到空输入的问题，并新增单元与 Compose 契约检查。
- 本机真实 Gateway 成功返回 `python_research_v1` 结果和受限日志；运行态 inspect 确认 `network=none`、UID 10001、只读根、无挂载、`cap-drop=ALL`、`no-new-privileges`、512 MiB、1 CPU 和 32 PIDs。超时与取消后均无残留研究容器。
- `0022/0023` 涉及外键的变更统一改用 Alembic batch 模式；空 SQLite 数据库已完成全链升级、两次最新迁移回退和重新升级，并新增自动化迁移往返测试，避免新环境初始化被 SQLite 的 ALTER 限制阻断。

## 2026-07-18：版本化个人中低频研究门禁

- 新增 `personal-medium-low-frequency-v1` 研究验收策略，除数据依赖外，正式检查有效观测数、交易次数、最大回撤和日均换手。
- 数据缺失、无候选结果或零交易属于阻断项，不允许批准；少于 252 个观测、最大回撤超过 35% 或日均换手超过 50% 标记为“需关注”，允许用户结合策略语义人工批准并保留复核审计。
- `ResearchRun` 新增策略版本和完整策略快照，dataset manifest 同步冻结本次门禁状态、规则、阈值与 findings；已有运行通过 `dependency-readiness-v0` 明确保留原始语义，不做伪回填。
- 新增 `20260718_0024` 迁移、三态策略单元测试、迁移往返检查、API/前端类型和研究历史展示；development 真实运行 `139b0630` 生成 7 个制品并显示新版策略与四类检查结果。

## 2026-07-18：统一研究历史查询

- 新增 `GET /api/v1/research/history`，按时间统一合并当前用户正式 `ResearchRun`、用户拥有的旧 `BacktestRun` 和迁移前无所有者公共记录，支持来源筛选与全局分页。
- 统一响应提供来源类型、运行类型、状态、质量、复核、引擎、指标、摘要、环境哈希和制品数量；不强行合并底层领域模型。
- 正式运行保留复核和制品操作；旧引擎记录统一标为未执行正式质量门禁且不可复核，公共兼容记录额外标记只读来源。
- 策略验证页切换到统一研究历史，同时保留 manifest、日志查看和人工复核；Chrome 验证新运行仍显示 7 个制品及两类制品入口。

## 2026-07-18：冻结研究快照与执行日志

- 成功研究运行新增 `dataset_snapshot`、`dataset_manifest` 和 `execution_log` 三类权威 gzip JSON 制品；manifest 记录标的与数据项覆盖、依赖状态，以及输入、代码、快照、环境和结果哈希。
- 冻结快照只包含传入沙箱的行情、Data Hub 记录和依赖状态，不包含数据库、Redis、JWT、数据源或券商凭证；写入前再次计算 canonical SHA-256 并与 `ResearchRun.dataset_snapshot_hash` 核对。
- 策略可使用 `print()` 输出诊断信息；标准输出和错误输出由沙箱捕获，每个流最多保留 256 KiB，不能通过 `file` 参数写向外部资源。
- 正式研究历史新增“快照清单”和“执行日志”入口，浏览器读取前继续核对 ETag 并解压制品，原始大快照不会随页面自动加载。
- development 通过 Chrome 发起真实异步回测，运行 `4eb3b6b8` 生成 7 类制品；页面可查看真实 manifest 和执行日志，浏览器无应用错误或警告。

## 2026-07-18：运行时健康探针

- 将 API 健康检查从静态占位信息升级为 PostgreSQL、Redis 和本地/S3 制品存储实时探针，并设置短连接超时与受控重试。
- PostgreSQL 属于核心依赖，失败时整体状态为 `FAILED` 且 HTTP 返回 503，Docker 与部署脚本可正确阻断流量；Redis 或制品存储不可用时整体状态为 `DEGRADED` 且保留 HTTP 200，避免非核心路径故障触发重启风暴。
- 探针错误默认只公开异常类型，避免连接信息泄露；受控的制品存储诊断保留可操作中文提示。
- development 真实验证 API、PostgreSQL、Redis 和本地制品目录全部为 `OK`，API、Web、数据库和 Redis 容器健康，Research Worker ping 成功。

## 2026-07-18：研究客户端切换到权威制品

- Web API client 新增研究制品读取：核对响应 ETag，使用浏览器 `DecompressionStream` 解压 gzip JSON，并按当前回测或参数扫描契约校验结果。
- 有 `domain_run_id` 的成功任务不再从 `JobRun.result` 回填页面；研究中心依次读取 `ResearchRun` 和 `result` 制品。无正式运行关联的旧任务保留兼容回退。
- Chrome 硬刷新后确认真实请求链为 `JobRun -> ResearchRun -> artifact/content`，完整回测结果可恢复且控制台无应用错误或警告。
- 策略验证页新增用户级正式研究历史，按时间集中展示质量、复核、指标、环境与制品，并允许直接复核任意历史运行。
- 新增 `20260718_0023` 迁移，旧引擎 `BacktestRun` 新记录保存用户归属；列表、详情、权益、交易和报告拒绝跨用户访问，迁移前无所有者记录保留只读公共兼容语义。

## 2026-07-18：研究质量门禁与人工复核

- 新增 `20260718_0022` 迁移，正式研究运行保存质量状态、结构化问题、复核版本、说明、时间和复核用户。
- Python 回测和参数扫描从实际 `data_dependencies` 计算质量门禁；缺失依赖会阻止批准，不再仅靠页面提示。
- 新增用户隔离的复核 PATCH API；批准、驳回和重新打开遵守显式状态机，使用 `expected_review_version` 原子防止并发覆盖。
- 驳回与重新打开强制记录说明；每次有效状态变化写入 `research.run_review` 审计日志。
- 研究中心新增质量状态、批准/驳回和重新打开入口，统一使用 shadcn/ui Dialog 与表单组件；修复 Portal 表单提交冒泡导致意外重复运行回测的问题。
- development 已通过 Chrome 真实完成“运行 -> 门禁阻断批准 -> 驳回 -> 重新打开”，数据库确认复核版本为 2 且存在两条审计记录；浏览器无应用错误或警告。

## 2026-07-18：强隔离研究执行面

- 新增独立 Sandbox Gateway；Research Worker 通过带内部 token 的协议提交无凭证快照，不挂载 Docker socket。
- Gateway 使用固定版本研究镜像创建逐次运行容器，强制 `network=none`、只读根文件系统、非 root、空挂载、capability 全移除、`no-new-privileges`，并限制 CPU、内存、进程、文件描述符、输出和墙钟时间。
- 研究 runner 新增标准输入/标准输出协议，输入不落共享宿主目录；超时或取消会按 `JobRun.id` 强制清理容器。
- staging/production 增加 `sandbox-gateway` 服务并纳入 `research-execution` profile；源码执行仍由 `RESEARCH_EXECUTION_ENABLED=false` 默认失败关闭。
- 增加 Gateway 配置验证、认证、协议身份和容器命令安全测试；Compose 检查覆盖独立镜像、profile 和 Docker socket 边界。

本切片完成 P0 的容器级强隔离实现。目标环境仍需构建并推送独立 Gateway 镜像，完成 Docker runtime 权限、断网、取消与残留容器现场演练；大制品存储仍是后续工作。

## 2026-07-18：正式研究运行持久化

- 新增 `ResearchRun` 领域模型和迁移；异步 Python 回测、参数扫描成功时，在与 `JobRun` 完成状态相同的数据库事务中持久化正式研究记录。
- `JobRun.domain_run_id` 提供稳定关联；重复投递已经完成的 Celery task 直接返回，不重复创建研究结果。
- 正式记录保存运行类型、引擎、市场、标的、参数、数据项、指标、摘要，以及输入、代码、数据快照、环境和结果五类 SHA-256 复现哈希。
- 研究结果默认进入 `pending` 复核状态，任务成功不再等同于研究结论已获批准。
- 新增当前用户隔离的 `GET /research/runs` 与详情 API；研究中心显示正式记录、复核状态和环境哈希。
- development 数据库已升级到 `20260718_0020`，并通过 Chrome 真实异步运行确认任务与正式记录关联；当前浏览器错误与警告为零。

## 2026-07-18：研究大制品存储

- 新增 `RunArtifact` 与 `20260718_0021` 迁移，按研究运行和制品类型唯一保存对象位置、媒体类型、压缩编码、大小、行数、SHA-256 和业务元数据。
- 新增本地目录与 S3 兼容存储适配器；staging/production 强制使用 S3，可连接 MinIO，开发环境使用共享命名卷。
- 回测结果自动生成压缩的完整结果、权益曲线、交易和 `record()` 制品；参数扫描额外生成候选结果制品。对象 key 由用户、任务和类型确定，重试不会漂移路径。
- 下载 API 先执行用户归属检查，再限制响应大小并核对对象 SHA-256；对象缺失、过大或完整性错误不会静默返回。
- Compose 新增一次性 `artifact-init`，只负责把本地卷交给 UID 10001；API 只读挂载，Research Worker 可写挂载。
- development 已通过真实异步回测生成 4 个压缩对象，数据库元数据共 771 字节且文件 SHA-256 可复核；研究中心显示正式记录拥有 4 个制品。

## 2026-07-18：研究中心迁移到持久化异步任务

- Web API client 改用 `/backtests/python/runs`、`/parameter-scans` 和统一 `/jobs` 查询/取消端点，并为创建请求携带 `Idempotency-Key`。
- 研究中心以服务端 `JobRun` 为状态事实：进入页面恢复最近任务，递归轮询活动任务，展示进度、步骤和尝试次数，支持取消并在终态回填回测或参数扫描结果。
- 删除同步 Python 回测和参数扫描 HTTP 路由，API 进程不再直接 `exec` 用户策略；Python 引擎集成测试统一经异步创建、Worker 沙箱和持久化结果链路执行。
- 新增任务恢复、轮询、取消和 API client 契约测试；浏览器关闭不再决定研究任务生命周期。

本切片完成 P0 的前端异步迁移和 API 去执行化；容器强隔离于同日后续切片实现，大制品存储仍是 P0/P1 后续工作。

## 2026-07-17：P0 持久化异步研究任务基础

- 新增通用 `JobRun`、`JobStep`、状态机、进度、heartbeat、错误、取消、结果和用户归属模型及 Alembic 迁移。
- 新增 Python 回测和参数扫描异步创建端点，使用 `202 Accepted`、`Location` 和可选 `Idempotency-Key`。
- 新增任务列表、详情和取消 API；同一幂等键与相同输入返回原任务，不同输入返回冲突。
- 引入 Redis + Celery Research Worker，数据库作为任务状态和结果事实来源，不依赖 Celery result backend。
- Compose 新增独立 `research-worker`，采用只读根文件系统、临时目录、进程限制和 `no-new-privileges`。
- 将策略运行期数据库访问改为预先生成的行情/Data Hub JSON 快照；一次性子进程不继承数据库、Redis、JWT、数据源或券商凭证，并受时间、CPU、进程、文件和输出限制。
- 新增 `research-scheduler`，每分钟回收陈旧 heartbeat；默认最多执行 2 次，保留每次 `JobStep` 并在耗尽次数后进入 `timed_out`。
- 在容器级沙箱完成前，Python 源码执行仅允许 development/test；staging/production API 明确阻断且 Worker profile 默认关闭。

本阶段完成 API 与研究进程隔离、无凭证子进程、持久化任务和陈旧任务恢复基础；后续于 2026-07-18 完成前端迁移与同步路由移除。

## 2026-07-17：生产级个人中低频量化目标设计

- 将产品定位从现有功能集合提升为以目标组合为核心的个人量化投资操作系统，明确 A 股、港股、美股和全球 ETF 的长期扩展边界。
- 确立 `Signal -> TargetPortfolio -> RebalanceProposal -> RiskCheck -> OrderPlan` 决策主链，策略不再直接产生可提交订单。
- 将目标运行时定义为“模块化单体控制面 + 隔离 Worker”，确定 PostgreSQL、Redis + Celery、Parquet + DuckDB、对象存储和独立 Broker Gateway 的职责。
- 补充研究代码隔离、持久化任务、point-in-time 数据、双回测引擎、投资政策、三层风险、订单幂等和券商对账不变量。
- 重写日常投资工作流，明确盘前、收盘后、每周和每月使用节奏，以及今日工作台、研究实验室、再平衡、风险、交易对账和复盘页面职责。
- 新增[量化框架与技术选型](../../../reference/quant-frameworks.md)，记录 QuantConnect LEAN、Qlib、vn.py、RQAlpha、聚宽、vectorbt、PyPortfolioOpt 和 Riskfolio-Lib 的借鉴与复用边界。
- 将路线图重构为安全执行底座、数据可信、目标组合、PaperBroker、研究验收、风险复盘、券商接入和有限自动化八个阶段，并指定“收盘后再平衡建议单”为第一条正式纵向切片。

本次只更新设计和计划文档，不把目标能力标记为已实现；当前完成度仍以[当前状态](../../../project/status.md)为准。

## 2026-07-15：投资决策闭环、跨页面连续性与模拟账本初始化

- 将今日总览的静态五步入口升级为六阶段状态机，按 `completed`、`action`、`waiting`、`blocked` 展示真实进度。
- 首页首屏新增“当前任务”，直接说明状态证据、门禁原因和下一步；异常优先级以紧急停止、安全与数据阻断为先。
- 首页补充市场、基础标的、候选池、策略和回测快照，用真实研究准备度决定流程状态。
- 新增模拟投资账本初始化接口和对话框，原子创建投资组合与 `simulated` 现金账户，明确不连接券商、不开放实盘。
- 将原先与指标卡并列的静态流程收拢为主工作流，指标与优先队列降为证据和异常辅助信息。
- 打通研究信号、订单计划、订单执行、成交记录和单笔复盘的可见决策来源；成交后可直接进入对应复盘。
- 数据、研究、交易和复盘工作区统一增加“返回今日任务”，局部任务完成后可回到首页继续主流程。
- 研究回测、参数扫描、策略保存和数据同步统一展示运行状态并互斥提交，错误状态直接提供数据依赖核验入口。
- 新增[投资决策工作流](../../../overview/investment-workflow.md)，统一首次使用、日常闭环、页面职责、门禁与分阶段优化方案。

验证结果：后端 365 项 pytest、Ruff、mypy（126 个源码文件），前端 310 项 Vitest、ESLint、TypeScript 和 Next.js production build 通过；UI 规范扫描与 `git diff --check` 通过。通过 Chrome 完成“成交记录 → 返回今日任务 → 投资决策闭环”的真实导航验证，并复核模拟账本对话框提交、首页状态刷新和设置中心账户回显；本轮控制台无应用错误或警告。

## 2026-07-14：前端全页面体验审计与共享层优化

- 在真实 development 环境中通过 Chrome 审视公开首页、认证页、今日总览、研究/交易/复盘/数据/设置中心全部子页及标的详情，共覆盖 28 个页面或关键状态。
- 统一收紧工作台标题、内容间距和信息块视觉层级，并为指标与只读信息补充 `dl`、`dt`、`dd` 语义。
- 修复今日总览五列指标卡在较窄桌面宽度下逐字换行的问题，指标卡改为分级响应式列数和纵向动作布局。
- 优化主壳内容宽度、移动端内边距与每日操作栏密度；补充减少动态效果偏好、文字渲染和文本选择样式。
- 将标的详情加载失败从单行错误提升为带页面身份、目标标的和恢复入口的可操作错误状态，并补充注册密码要求说明。

验证结果：Web ESLint、TypeScript、306 项 Vitest、Next.js production build、UI 规范扫描和 `git diff --check` 通过；Chrome 覆盖 1368px 桌面、768px 窄桌面及 400×728 移动设备视图，控制台仅有 React development 提示，无应用错误或警告。

残余风险：本轮以本地 development 与空库/最小数据状态为主，未覆盖 Safari、Firefox、真实券商连接、长列表和大规模真实行情数据下的视觉密度；发布前仍需按发布验收执行生产配置和真实数据冒烟。

## 2026-07-14：文档体系重组

- 建立“总览设计、开发指南、运维手册、参考契约、项目状态、历史档案”六类文档边界。
- 将 V0/V1 重复说明合并为稳定的产品边界，并把版本演进移入历史档案。
- 将工程设计和系统架构的重复内容拆为系统架构与领域模型。
- 将交接信息并入当前状态，避免分支和完成度在多处漂移。
- 将本地开发、备份恢复补入运行手册，并将完成的 Compose 设计与实施方案归档。
- 建立主题权威来源、文档生命周期和维护检查规则。

后续复核进一步修正了首轮结构中的兼容性妥协：

- 删除 `docs/frontend_ui_guidelines.md` 一级专项入口，将规范合并为 `development/frontend-ui.md`。
- 将本地开发与测试从 `operations/` 迁入 `development/`。
- 将生产迁移、配置和路由冒烟拆为独立的 `operations/release-validation.md`。
- 将 `planning/` 更名为职责更准确的 `project/`。
- 合并重复的 Compose 设计与实施计划为单份历史记录。

验证要求：Markdown 相对链接、旧路径引用、`git diff --check` 与文档事实扫描必须通过。

## 2026-07-14：四环境 Compose 统一运行架构

- 以 `compose.yml` 为公共层，建立 development、test、staging、production 覆盖文件。
- `scripts/wealth-quant` 成为 Compose 组合、测试和发布的统一入口。
- API/Web Dockerfile 改为 development、test、production 多阶段构建。
- test 环境一次性运行并清理；staging/production 复用 Caddy 部署拓扑。
- 建立环境模板、secret 校验、production 高影响操作确认和部署前备份。

详细背景、设计决策和实施结果见[Compose 统一运行架构记录](../../2026-07-14-compose-runtime-architecture.md)。

## V1 数据与工作流增强

### DataHub 基础

- 建立 provider、job、quality issue、lineage、source selection、raw snapshot 和通用 data item 模型。
- 新增 `/api/v1/data/*` 控制面和 `/data` 前端入口。
- 清理前端固定样本行情和固定默认证券。

### A 股真实数据入口

- 建立 TuShare fetch contract、fixture normalizer 与 token 配置。
- 建立 AKShare supplemental provider 和部分 fallback 能力。
- 增加 A 股证券、交易日历、日 K、复权因子和基础财务执行器。
- 股票画像和自选股展示数据新鲜度与开放质量问题。

### 空库启动与 DataHub 工作台

- 增加 A 股启动引导和 `execute_now=true` 数据任务。
- 拆分数据项、数据源、同步与运行记录工作区。
- 建立 provider API spec、raw fetcher、raw snapshot、adapter registry 与 `data_item_records` 链路。
- 建立 `/research`、`/trading`、`/settings` 工作流中心。

阶段性验证曾覆盖目标 API pytest、Ruff、mypy、前端 Vitest、lint/typecheck/build 和路由冒烟。由于实现持续演进，这些历史数量不代表当前基线；合并前按[测试指南](../../../development/testing.md)、发布前按[发布验收](../../../operations/release-validation.md)重新执行。

## V0 基础闭环

V0 历史上按 M0-M12 推进，形成 `v0.13.0` 小资金实盘准备态，覆盖：

- 工程、认证、市场主数据、行情、自选股和新闻。
- 策略、信号、回测、组合、风控和模拟订单。
- 复盘、收益归因、生产部署基线和券商安全门。

“小资金实盘准备态”仅表示具备 L2 安全基础，不表示真实券商或自动实盘已开放。版本明细见[里程碑档案](../../v0-v1-milestones.md)。

## 记录规则

- 只追加已经完成且有实现或验证证据的阶段。
- 验证记录写命令类别、结果、日期和残余风险，不把历史测试数量当作当前承诺。
- 设计原因写入稳定设计或档案；操作步骤写入运行手册。
- 当前分支和未提交工作只写入[当前状态](../../../project/status.md)。
