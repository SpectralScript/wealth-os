# 当前状态

类型：项目状态
状态：维护中
最后核验：2026-07-25
权威范围：当前实现成熟度、进行中工作、已知缺口与接手信息

## 状态摘要

| 维度 | 状态 | 说明 |
| --- | --- | --- |
| 工程基础 | 已建立 | monorepo、API、Web、迁移、测试、Compose、CI 与运维脚本 |
| 数据基础 | 五条核心产品切片可用 | A 股日频行情、交易日历、停复牌、复权因子和公司行动已具备 raw 获取/重放、异步 Pipeline、DuckDB Parquet 查询、质量门与 Snapshot/Release；既有 DataHub 继续兼容运行 |
| 研究流程 | 可用并持续增强 | 自选股、新闻、宏观/资金流 point-in-time 证据、策略、信号、回测、Qlib 原生因子研究、研究工作台和持久化异步任务 |
| 交易流程 | L2 可用 | 组合、风控、订单草稿、人工批准、simulated/paper 安全路径 |
| 复盘流程 | 可用并持续增强 | 日度、单笔、错误、月度、FIFO/币种归因、TWR、政策基准和回撤 |
| 用户任务编排 | P0 已完成，P1 持续增强 | 服务端权威投影生成今日任务、阻断和恢复动作；研究、交易和复盘已建立返回主流程入口 |
| 生产运行 | 本地基线已验收 | 四环境 Compose、独立 Data/Research/Broker Worker、可选强隔离 Sandbox Gateway、Caddy、监控与备份恢复；目标环境现场验收待完成 |
| 真实自动交易 | 未开放 | QMT/PTrade 只读 agent 安全控制面已建立；原生 SDK bridge、真实账户证据和交易 adapter 尚未完成，遗留 IBKR/Futu 路径不再受支持 |

## 当前用户路径

认证后主要工作区：

- 数据：`/data`、`/data/products`、`/data/products/[productCode]`、`/data/sources`、`/data/sources/[providerCode]`、`/data/runs`、`/data/quality`、`/data/snapshots`；`/data/items` 保留兼容。
- 研究：`/research`、`/research/[workspace]`，以及行情、证券、自选股、新闻、策略、回测页面。
- 交易：`/trading`、`/trading/[workspace]`，以及组合、风控、订单与券商页面。
- 复盘：`/reviews`、`/reviews/[workspace]`、`/performance`。
- 设置：`/settings`、`/settings/[workspace]`、`/settings/sessions` 与系统状态。

旧的单点页面仍可能作为兼容入口存在；是否重定向以实际 Next.js route 为准。

## 已稳定的关键能力

- 本地生产发布预验收已通过隔离全量测试、空库迁移往返、生产镜像非 root/只读检查、服务与 Worker 健康检查以及备份恢复 dry-run。目标 staging/production 的真实 secret manager、镜像仓库、数据库、对象存储、入口路由、恢复介质和 Sandbox Gateway 尚未提供，不能把本地结果记作现场上线验收。
- 用户、角色、JWT、到期前主动轮换的 refresh session 与审计日志。
- 市场、交易所、证券、交易日历、交易时段和历史生效规则。
- 日 K、数据导入、质量检查、证券画像和数据新鲜度。
- 公司行动账户权益与事件账本：精确登记日快照、现金应收/到账、有符号证券数量变化、FIFO 批次守恒、模拟账户幂等入账，以及券商实际股息/预扣税/现金替代/拆并股唯一匹配与人工处置。权威文件驱动的现金并购、强制赎回和退市现金结算可全量注销模拟持仓并保存批次释放成本/处置价款；权威代码变更以 `scheduled / blocked / applied` 状态维护永久证券身份、ticker 有效期、当前持仓和未提交计划，活动订单时失败关闭。主数据退市不会猜测清算价。遗留 IBKR Flex 与富途 OpenD adapter 仅保留迁移前历史事实的受审离线导入能力，不代表实时连接或真实交易支持。
- 显式价格口径：交易与事件回测固定使用 `raw`；标准事件回测冻结公司行动 research Snapshot 并由事件账本处理现金和证券变化。研究 API 提供带因子血缘的 `qfq/hfq`，缺失因子失败关闭。
- TuShare `suspend_d` 停复牌状态：完整日覆盖、日内状态边界、不可变修订、质量问题、血缘、手动同步与工作日三次自动刷新。
- DataHub provider catalog、配置、健康检查、data item、source selection、job、raw snapshot、adapter、quality issue 与 lineage；provider 管理、维度主备源选择、overview/dimensions 输入查询、任务列表/工作台、质量问题、通用记录、血缘查询以及 GICS/ETF 正式导入已由 application 用例承接。正式 GICS Direct / History 受控导入会整批校验永久标识、有效期和四级分类，并按实际交付时间保存 point-in-time 版本。
- 数据产品五条纵向切片：`cn_a_daily_bars`、`cn_a_trade_calendar`、`cn_a_trading_statuses`、`cn_a_adj_factors` 和 `cn_a_corporate_actions` 已建立版本化产品/来源契约、`PipelineRun` 与 `JobRun` 显式关联、transactional outbox，以及 `incremental`、`backfill`、`replay`、`snapshot` 四种运行。Data Worker 将 provider 原始响应先保存为不可变 `DataRawObject`，再标准化、写兼容热投影与 Parquet，以输入血缘、SHA-256 manifest、产品专属质量结果、不可变 Snapshot 和追加式 Release 固定版本。研究任务冻结日 K与复权因子，组合风险和绩效冻结日 K、复权因子与公司行动；再平衡与订单进一步同时冻结交易日历和停复牌。各消费者均做 Snapshot/热投影双读并可由 Pipeline 反查；交易批准、转单或 production 提交遇到缺失、漂移或 Release 换代时失败关闭。前端按产品契约创建获取 Pipeline。旧入口、其它消费者和跨运行 raw 去重仍未迁完，不得把该切片视为 DataHub 全量替换。
- TuShare/AKShare 公告与新闻同步会在保存三时态 `DataItemRecord` 后自动形成研究文档、事件和证券关联；研究侧保留 DataHub record ID、数据项、provider 血缘、已知/入库时间、内容摘要和 HTTPS 原文入口，重复同步按来源外部 ID、规范 URL 或内容哈希幂等更新。
- 公告 PDF 已具备默认关闭的独立 Data Worker 归档与正文提取任务：按不可变 evidence record 建立归档版本，限制精确 HTTPS 主机白名单、公网 DNS、重定向、媒体类型、PDF 文件头和 16 MiB 默认上限，写入本地/S3 对象存储并保存 SHA-256、大小、状态和重试证据；随后由无 secret 的受限 `pypdf` 子进程按解析器版本提取内嵌文本层。研究界面可查看归档/提取状态、正文摘录，并在最多 500 条候选内检索标题、摘要和正文。
- 研究“数据证据”工作区按显式 `as_of` 提供宏观和资金流 point-in-time read model：宏观按 provider+指标选择最新业务期间及该期间最新可知修订，资金流按 provider+范围+标的使用相同规则；响应保留 record ID、来源哈希、版本数、已知/入库时间和开放质量问题，不跨异构 provider 自动合并或推导交易结论。
- 自选股、新闻、策略版本、信号、研究回测和结果报告。
- `JobRun`、`JobStep`、`ResearchRun`、用户级查询、幂等创建、取消、正式结果关联、质量门禁、人工复核和 Celery Research Worker。
- 双路径参数探索：纯目标权重契约驱动 vectorbt 快速初筛，事件引擎按正式整数手与费用语义精确复排，并对选中候选执行逐日点时前缀、事件信号和订单重放三重审计；探索结果明确不能单独晋级。
- Qlib 原生因子研究：固定 pyqlib 0.9.7，以冻结快照构建显式分段 DatasetH，只允许 Ridge/LightGBM 白名单模型，通过 Recorder/SignalRecord 形成预测、Recorder、安全 JSON 模型状态和因子载荷制品；系统重算标签与分类证据，运行固定人工复核且不能直接晋级策略。
- 组合、账户、持仓、现金、风险检查、订单计划、模拟成交和复盘。
- 可对账日度绩效：收盘到收盘收益、成交/资金恒等式、逐标的归因、FIFO 持仓批次的跨日策略来源归因、输入哈希与自动收盘后重建；已对账记录可形成现金流调整 TWR、政策基准、超额收益、波动和水下回撤时间序列。券商零股现金替代只计一次证券收益；已结算公告修订不会静默重写历史事件或绩效。
- 持仓批次账本：买入按冻结策略/袖套来源拆分含费用成本基础，卖出按 FIFO 核销并保存实现盈亏；旧持仓明确迁移为未分配批次。
- 当日不可变组合风险快照：日 K、复权因子和公司行动默认分别冻结具体 `production` Snapshot/Release，经 DuckDB 读取并与兼容点时热投影双读；随后以本位币 PyPortfolioOpt Ledoit–Wolf 协方差、正式 FX 历史、正态与固定权重历史模拟 95% VaR / ES、Student-t 加事件簇 Bootstrap 的 20 日前瞻 95%/99% VaR / ES 和回撤分位形成结果，并保存历史最差日、风险贡献、质量状态与输入血缘；同时冻结所选账户的公司行动权益、账本事件、批次分配和券商结算状态。
- 可解释组合优化候选：PyPortfolioOpt 受约束最低方差、固定现金、单票/换手/L2、行业/因子相对中性和风险预算约束；运行、不可行诊断和逐项证据不可变，人工采纳只创建新目标版本。
- 目标专属组合风险门禁：当前/目标权重投影、波动率/VaR/HHI 预算、账户证据复核，以及基于历史成交量参与率的持仓退出天数阻断；风险快照或建议形成后出现新的公司行动事实时，批准和转单要求重新计算。
- 目标行业/币种暴露门禁：正式 point-in-time TuShare/申万行业证据、ETF 跟踪指数代理穿透、逐仓位分数型行业暴露与来源冻结、组合币种权重和建议前证据复核；启用后缺失分类或 ETF 穿透覆盖不足不会继续下单。
- 目标因子暴露门禁：`WEALTHQUANT_STYLE_RISK_V2` 使用正式日 K 与点时复权因子计算 60 日实现波动率、12-1 动量和相对政策基准的 252 日市场 Beta；逐仓位绑定不可变载荷记录，组合上下限与最大陈旧天数在保存目标和计算建议时双重复核。
- 研究因子风险：批准前的历史载荷由系统生成下一交易日收益、过去 20 个可见交易日成交额平方根权重，以及 point-in-time 行业、正式市场国家和点时财务分组证据；正式发布以通用多组分类控制 WLS 估计因子/类别收益，用 Ledoit–Wolf 形成因子协方差，并从残差历史形成收缩后的逐证券特异风险。目标风险快照展示各控制组状态、组合因子暴露、因子/特异/完整建模波动、建模覆盖比例和两类贡献；单一类别明确不适用，缺失或稀疏证据独立降级。
- 空库用户可从今日总览初始化模拟投资账本；该动作不会连接券商或开放实盘。
- 今日总览由 `GET /api/v1/dashboard/overview` 单次返回权威六阶段投影；数据、账本、研究、计划与风控、执行和复盘状态只在后端推导，前端不维护第二套跨域状态机。
- 研究中心由 `GET /api/v1/research/overview` 单次返回首屏有界投影：市场、8 个候选标的、观察清单、8 条事件、策略、8 条活跃或深链目标信号、5 条运行和 5 条回测共享同一响应；市场规则、标的画像和关联上下文在选中后按需加载。信号和策略运行按当前用户私有策略与系统内置策略隔离。
- Research 工作区已直接依赖 Research、Market 和 Data 领域 client；统一 `api-client.ts` 对这些能力仅保留兼容转发，自动化架构测试阻止工作区重新耦合统一入口。
- Data 工作区已直接依赖 Data 领域 client，概览、provider、任务、质量、记录及 GICS/ETF 受控导入不再通过统一 `api-client.ts`；旧入口继续提供兼容转发。
- Review 工作区已直接依赖 Review、Portfolio 和 Trading 领域 client，日常记录、交易复盘、错误沉淀、绩效分析、账本快照和月度总结不再通过统一 `api-client.ts`。
- Settings 工作区已按事实所有者直接依赖 Settings、Auth、Portfolio、Market Data、Broker、Broker Statement、Corporate Action 与 Research client；Auth 生产组件也已脱离统一 `api-client.ts`。
- Trading 工作区已直接依赖 Trading、Rebalance、FX Conversion、Risk、Optimization、Corporate Action、Broker、Portfolio 与 Research client；`api-client.ts` 仅保留兼容 re-export，所有生产 feature 均不再依赖它。
- 研究信号可携带来源进入交易计划，成交可深链进入复盘；交易记录和单笔复盘展示来源信号、计划与执行证据。
- 数据、研究、交易和复盘工作区均可返回今日任务；研究长操作具有统一运行态、互斥保护和数据依赖恢复入口。
- `BrokerAdapter`、paper 路径、安全开关、紧急停止和真实交易总开关。
- 券商凭证 AES-256-GCM 信封加密、掩码、值轮换、主密钥重包裹、吊销清密文、权限与审计边界。
- development/test/staging/production 统一 Compose CLI。
- `/health` 与 `/api/v1/health` 实时探测 PostgreSQL、Redis 和本地/S3 制品存储；核心数据库失败返回 HTTP 503，非核心依赖异常进入可观测的降级状态。

## 进行中的工作

当前工作树包含尚未形成稳定发布基线的 Python 策略源码、异步回测、参数扫描和任务增强。研究中心与 API client 已迁移到持久化 `JobRun`：可在页面加载时恢复最近任务、轮询进度、取消运行并回填终态结果；同步 Python 研究路由已移除，因此：

- 只能在研究环境运行，不应视为受信任插件或生产执行器。
- Worker 已将数据库查询前移为 JSON 快照；development/test 使用无凭证、限资源的一次性子进程。
- staging/production 可通过独立 Sandbox Gateway 创建逐次运行容器；容器固定 `network=none`、只读根文件系统、非 root、无挂载、无应用凭证，并限制 CPU、内存、进程数、文件和输出体积。Research Worker 不持有 Docker socket。
- 部署环境默认 `RESEARCH_EXECUTION_ENABLED=false` 且 `research-execution` profile 不启用；只有 Sandbox Gateway 就绪并完成现场验收后才能同时开启开关与 profile。
- 独立 Scheduler 已能回收陈旧 heartbeat、重试一次并在耗尽次数后标记 `timed_out`。
- Python 回测与参数扫描成功后会原子生成正式 `ResearchRun`，保存代码、数据快照、环境与结果哈希并进入待复核状态；重复任务投递不会产生重复领域结果。
- 正式运行使用版本化 `personal-medium-low-frequency-v1` 门禁检查实际数据依赖、有效观测数、交易次数、最大回撤和日均换手，生成 `ready` / `review` / `blocked`；阻断项禁止批准，需关注项允许人工判断。批准、驳回和重新打开使用乐观版本号防止覆盖，并写入 `research.run_review` 审计日志。
- `python_vectorized_scan` 使用 `personal-medium-low-frequency-vectorized-scan-v1`：最多 100 个参数候选先由 vectorbt 近似成本初筛，最多 20 个候选由事件引擎按正式手数与最低费用精确复排；选中候选同时检查逐日 point-in-time 前缀不变性、纯目标权重与事件信号一致性及订单带重放。全样本选择始终保持 `review` / `promotion_eligible=false`，只能进入后续 walk-forward。
- `qlib_workflow` 使用 `personal-medium-low-frequency-qlib-native-v1`：显式校验三段样本、实际交易日 purge、预测覆盖与永久身份，把 Qlib 临时 Recorder 规范化为统一制品；支持 pyqlib wheel 的 development/test 运行时包含固定依赖，Linux arm64 核心 test 镜像明确跳过可选原生冒烟，staging/production 由 Gateway 仅为该任务选择在 `linux/amd64` 构建并验收的独立 `QLIB_SANDBOX_IMAGE`。
- 策略验证页加载当前用户最近 20 条统一研究历史，按时间合并正式 `ResearchRun`、当前用户旧引擎回测和迁移前公共只读回测；正式运行可复核，旧记录明确保持只读。
- 每次成功运行额外保存冻结数据快照、快照 manifest 和执行日志；策略 `print()` 输出在沙箱内最多保留 256 KiB，正式研究历史可直接校验并查看 manifest 与日志。
- 通用 `DataItemRecord` 已支持 `effective_at`、`known_at`、`ingested_at` 和按 `source_hash` 追加修订；Python 研究协议 v3 在每日决策时点执行 point-in-time 过滤，并冻结数据版本和 `instrument_ids_by_symbol` 证券身份映射。
- 日线研究引擎已使用 `daily-open-decision-v1`：开盘决策看不到当日完整 OHLCV，收盘后信号顺延到下一交易日开盘成交，语义版本参与环境哈希和 manifest。
- `Instrument.id` 已作为永久内部标识，ticker 有效期历史、历史代码查询和别名搜索已落地；TuShare 公司行动可同步为不可变修订，日 K、版本化复权因子和基础财务均关联该标识，证券画像可直接查看身份与事件证据。
- 订单草稿、执行订单、成交和持仓已贯穿同一 `instrument_id`；新建模拟账本自带默认现金风控，可直接完成预检查、批准、模拟成交和持仓更新。
- 版本化目标组合与再平衡首条主链已落地：可从当前账户载入权重，保存永久身份目标版本，按现金、持仓、价格、阈值、整数手和可卖数量生成建议，经乐观版本审批后转换为现有订单草稿。
- 再平衡建议在有效期内按输入快照幂等复用，过期后生成新一代建议；批准与转单写入审计日志，development 已完成目标、建议、审批、转单和永久身份真实浏览器验收。
- 版本化 `InvestmentPolicy` 已接入目标和建议：默认政策、允许市场、现金区间、单票上限、换手上限和最小调仓均可在工作台维护并进入输入快照；尚未提交或缺少可靠预占的计划会阻断新建议，转单前再次检查竞态。
- 政策或同名目标产生新版本后，旧目标与未转换建议会显式进入 `policy_outdated` / `superseded`，页面保留历史证据但禁用计算、批准和转单。
- 用户可用审查版本和必填原因明确拒绝尚未转单的建议；拒绝状态、原因、时间与审计事实永久保留，已拒绝建议不能再批准或转单。
- `transaction-cost-v2` 已进入版本化投资政策：支持成交额/按股费率、佣金上下限、逐组件取整和买卖方向，默认覆盖 A 股过户费/印花税、港股印花税及交易征费、美股 Section 31 与 FINRA TAF；建议、订单、模拟成交和回测可复用同一冻结规则，v1 历史快照保持原解释。
- 多账户跨币种再平衡已接入：风险快照和建议共用用户所选账户集合，组合层按正式 FX 和显式 `base_currency` 只计算一次目标差额，证券腿保留本地结算币种并只路由到匹配账户；逐腿和订单草稿冻结计划账户，提交时不能改投。
- 已接入显式换汇计划：simulated 账户经独立幂等键原子写入双边现金流水。遗留 IBKR broker 换汇实现已退出支持范围，不得用于 production；QMT（miniQMT）和 PTrade 如需真实换汇，必须在各自 connector 中另行建立并验收最小权限协议。换汇结算后必须重新计算再平衡，旧建议不可直接转单。
- 再平衡逐腿已冻结估值来源、目标日交易日历、适用市场规则和涨跌停边界；缺少正式行情日期、日历缺失/休市或价格限制不确定性会进入需关注，明确禁用交易的规则会阻断。
- 版本化 `RiskBudget` 已接入目标和建议：按市场维护确定性压力冲击，限制组合压力损失与单票压力贡献；预算更新会使旧目标和建议失效，批准与转单会重验活动预算。
- 风险预算可启用行业/币种硬门禁并维护单一行业、单一币种上限。工作台可选 TuShare 行业、申万或已接入正式数据的 GICS；A 股证券可读取不可变 TuShare 分类或 `cn_sw_industry_membership` 时点版本。ETF 优先使用七日内、权重与永久身份覆盖均达 99.5% 的发行人每日实际组合；否则使用同源正式指数代理，再以 130 日内定期报告为最后实际持仓依据。PCF 单独保存为申赎证据，永不冒充实际持仓。目标持仓冻结快照、成分、跟踪/权重/分类记录和覆盖率，建议计算再次核对。
- 风险预算可独立启用 `WEALTHQUANT_STYLE_RISK_V2` 因子门禁，当前支持 60 日年化实现波动率、12-1 动量与 252 日市场 Beta 的通用上下限。Beta 复用投资政策正式基准并冻结双方点时输入；价格历史、共同日期、逐日复权、基准方差、时效或模型支持任一不满足即阻断。`WEALTHQUANT_PRICE_STYLE_V1` 只用于重放既有波动率/动量目标，不接受 Beta。
- 已批准研究可通过 `record_factor()` 形成独立历史横截面 zscore 制品，并发布为不可变 `FactorModelRelease`。发布校验研究质量/复核、制品哈希、永久身份、共同覆盖和标准化统计；合格历史通过成交额加权、多组分类控制回归和 Ledoit–Wolf 形成因子/类别收益、协方差与收缩特异风险，目标风险快照据此计算因子和逐证券特异贡献。国家使用市场主数据 ISO 代码；盈利能力和杠杆只使用启用的 primary provider 点时财务记录。Qlib CSV/Parquet 可通过版本化受审转换器附加可选权重、行业和额外分类控制证据到批准前研究运行，但不能覆盖制品或直接写风险表。
- submitted 订单已原子预占账户现金或持仓可卖数量；simulated 成交与撤单会释放预占并写入审计。再平衡把可靠活动预占折算为预计持仓，订单或预占状态变化后强制重算。
- 订单计划已冻结分市场成本模型、预计成交价/毛金额、佣金、税费、滑点和净现金影响；买单按预计总现金支出预占。simulated 成交按冻结模型保存完整成本拆分并以净现金事实入账，交易计划、执行记录、成交明细和复盘均可解释同一成本链。
- simulated 订单支持输入本次成交数量并分多笔完成；订单/计划部分成交状态、累计成交量、剩余量、成交均价、唯一执行号和多笔成本分配已落库。每笔成交仅消耗对应预占，剩余现金或可卖数量继续锁定，部分成交后撤单只释放余量。
- 订单批准前会重新检查证券上市期、交易日历、交易时段、市场规则和截至提交时可知的停复牌事实。停牌或规则禁交易会在预占和券商调用前阻断；production 的非 simulated 路径缺少关键市场证据，或最新交易状态不是提交当地交易日时 fail-closed。成功订单冻结提交快照，失败审批回滚但保留两类审计。
- paper 订单已保存外部订单号、环境和券商状态；券商 event ID、payload hash 与 execution ID 形成双层幂等，分笔成交、撤单和拒单回报可以原子推进现金、持仓、订单状态及剩余预占。显式账户快照对账覆盖现金、持仓、活动订单和有界账单窗口内的成交价/佣金/税费，重大差异会自动启用 `reconciliation_block` 并阻断后续提交。
- paper/实盘撤单已采用 `cancel_pending` 两阶段状态：请求被 adapter 接受后仍保持现金或可卖数量预占，等待期间允许继续成交，最终撤单回报才释放余量。外部券商回调使用时间戳、完整路径和原始 body 的 HMAC-SHA256 验签，并继续执行事件幂等。
- 券商连接、内部组合账户和外部账户号已通过 `BrokerAccountBinding` 显式映射。已验签账户快照会立即对账，独立 Broker Worker/Scheduler 定时复核快照新鲜度；缺失、过期或存在重大差异时自动阻断提交，且同一执行范围内必须全部启用账户通过后才能解除。
- 券商订单与账户快照回调已按 connection ID 隔离密钥，并允许当前/上一把密钥完成无中断轮换；production 禁止退回全局兼容密钥。对账差异可由 admin/trader 记录已修复或忽略的处置说明，人工处置不会解除安全开关，下一次完整快照仍是唯一恢复依据。
- PaperBroker 已具备确定性的请求前/请求后故障注入演练；同一 client order ID 在“已接受但响应丢失”后重试保持幂等。组合 kill switch 已验证在资源预占和 adapter side effect 前阻断，故障注入器不能在 production 构造。
- 组合风险工作区已接入 `pypfopt-ledoit-wolf-base-currency-v2` 当日快照：真实持仓按永久证券身份聚合，日线、复权因子和正式 FX 按当日知识截止，跨币种价格、现金和持仓估值统一换算到组合本位币；FX 窗口缺口失败关闭，开放质量问题或复权/时效缺口降为 `review`。快照冻结模型、参数、指标、贡献、矩阵、输入 ID、FX record 和 SHA-256，可在页面一键更新。
- 再平衡工作台已接入 `pypfopt-efficient-frontier-min-volatility-v1`：仅使用当前活动目标同日最新 `ready` 风险快照，在固定现金下约束单票、换手、行业/因子中性、风险预算行业/币种/因子及压力损失；候选显示权重变化和逐项证据。采纳需要理由与乐观版本，只创建新目标，不生成订单。
- 风险快照已接入 `fixed-weight-historical-simulation-95-v1`：在与协方差模型相同的 point-in-time 本位币价格矩阵上分别重放当前/目标固定权重组合，输出经验 95% VaR / ES、最差日、偏度、超额峰度、最差场景贡献和当前组合历史最大回撤。再平衡的 VaR/权益预算按正态与目标历史 VaR 两者较大值保守执行。
- 风险快照已接入 `student-t-and-block-bootstrap-forward-scenarios-v1`：当前/目标组合分别生成 20,000 条可重放的 20 交易日零漂移路径，保存两个引擎及逐指标保守包络。目标保守 ES 95% / 权益超过 `max_portfolio_stress_loss` 时阻断调仓；该概率口径用于情景占比，不作为收益预测。
- 正式 FX 已接入 Federal Reserve H.10/FRED：设置页可按需回补两年 USD/CNY、USD/HKD 与可审计派生 HKD/CNY；独立 Data Scheduler/Worker 每周二增量回看 45 天，不依赖研究执行 profile。相同官方值幂等复用，修订追加版本；任务、质量问题、来源 URL、原值、派生公式和逐条 record 血缘均可追溯。
- A 股停复牌已接入 TuShare `suspend_d`：数据项工作台可立即执行，A 股启动引导在交易日历后同步；Data Scheduler 在工作日 08:45、09:20、12:50 刷新，Worker 回看 7 天。成功完整清单为全部有效股票/ETF 生成显式状态，修订追加校正版本；缺日历、未知身份、无效时段或上游失败会保留失败任务和质量问题。
- 再平衡建议支持批准前逐腿下调或跳过：算法原始数量与原因不被覆盖，人工修改按审查版本永久留痕，并用冻结成本参数重算费用、滑点、净现金、现金容量和换手；development 已完成真实浏览器与 PostgreSQL 纵向验收。
- 目标组合支持多策略资金袖套：两个以上启用策略版本可分配独立资金和袖套内证券权重，重叠证券合并但贡献不丢失；策略版本、可选来源运行、贡献权重、overlap 和审计证据已进入 PostgreSQL 与工作台。
- 订单计划已冻结 `ownership_allocation`；策略信号和多策略再平衡买入成交会形成版本化策略批次，手工与无法证明来源的同步持仓不会被系统猜测归属。
- 再平衡工作台支持两条以上待审建议的原子批量批准；每条建议使用自己的乐观版本与批准说明，任一项失败时整批不落库。development 已验证两条 `review` 建议同时批准、各自审计并在验收后拒绝清理。
- 继续按路线图完成目标部署演练；每个切片同步更新 API、测试和运维文档。

## 已知缺口

### 数据与研究

- Research Worker、Research Scheduler、Broker Worker、Broker Scheduler、无凭证子进程沙箱、强隔离容器 Gateway 和陈旧任务恢复已建立；Data Worker/Scheduler 已承接官方 FX、工作日 A 股证券主数据、A 股停复牌、轻量策略健康维护及连续失败告警重试，其他数据集以及组合风险和报告领域的独立 Worker 尚未完成。策略健康告警已具备失败周期去重、恢复事件、HMAC 签名、不可变投递证据和退避重试；目标环境仍需从 secret manager 注入真实 endpoint/secret 并完成接收端演练。
- 用户创建的 DataHub 排队、立即执行和 A 股 bootstrap 已用 `domain_run_id` 关联 `DataJob` 与统一 `JobRun`，数据运行工作台可显示进度、失败原因并取消排队任务；日 K 兼容任务的 `domain_run_id` 指向 `DataPipelineRun`，再由 `DataJob.pipeline_run_id` 映射旧任务读模型。执行详情按用户隔离。风控、订单和部分报告当前仍是同步领域命令或内部维护任务，后续异步化时必须直接接入同一控制面。
- TuShare/AKShare 公告 PDF 的通用独立归档、文件哈希、内嵌文本提取和有界条件检索已落地，但仍需为真实发行人、交易所和 SEC 建立经现场验证的 host/provider adapter；HTML 原文、扫描件 OCR、正式搜索索引/相关性排序、内部授权下载和内容级质量检查尚未实现。现有中国宏观与 A 股资金流记录已进入研究 point-in-time 证据面，但 provider 字段标准化、更多指标/范围和海外数据覆盖仍需扩展。TuShare A 股一级行业、申万成员关系和正式授权 GICS 文件入口已进入主数据链路；目标环境仍需配置真实 GICS 订阅并导入获授权交付，代码仓库不内置专有公司分类。
- LLM Gateway、prompt 版本、成本控制和结果审核尚未实现。
- 强隔离镜像已在本机完成 production 构建、Docker socket readiness、成功执行、超时、取消和残留容器演练；目标 registry、staging/production 主机及其告警链路仍需按同一清单现场验收。
- 回测完整结果、权益曲线、交易、记录、参数扫描候选、冻结数据快照、快照 manifest 和执行日志已同步写入本地/S3 兼容 `RunArtifact`；研究中心从 `result` gzip 制品恢复结果，并可查看 manifest 与日志。`JobRun.result` 仍作为旧客户端兼容副本，完成兼容窗口后才能删除大 JSON。
- 当前普通研究质量门禁已覆盖数据依赖、样本长度、零交易、最大回撤和日均换手；`python_strategy_validation` v2 已实现滚动训练选参、完全后置样本外窗口、正式基准/超额收益、参数众数稳定度、1×/1.5×/2× 成本压力，以及 vectorbt 对规范成交带的逐 Fold 组合记账重放。`python_vectorized_scan` 已实现独立纯目标权重契约、vectorbt 快速初筛、事件引擎精确复排和点时/信号/订单三重审计；两类运行的版本、差异、阈值与不支持原因均保存为不可变制品。
- Python 策略已有正式晋级与生命周期状态机：同一用户的已批准探索扫描和 v2 验收必须在源码、市场、证券、数据依赖和稳定参数上完全对齐，才会生成不可变策略版本与 `StrategyVersionPromotion`。版本支持活动、暂停和不可逆退役，恢复采用乐观锁并要求 `personal-strategy-health-v1` 为 `healthy`；验证证据超过 90/180 天分别进入关注/阻断。重新打开或驳回任一研究运行会自动撤销晋级并暂停版本；production 准入和每次提交重新验证完整结果、契约、复核代次、源码、参数、数据依赖和健康状态。
- 策略健康已进入常驻 Data Scheduler/Worker：每日 07:30 按政策/日期创建幂等扫描批次，为每个活动用户 Python 版本保存不可变检查。关注项要求人工复核但不暂停，阻断项保留根因并系统审计后自动暂停；永不自动恢复。研发工作台可查看人工、定时、恢复、实盘准入和订单提交的检查历史。
- 连续策略健康扫描失败已接入外部签名 webhook：默认第二个不同计划日失败触发唯一 incident，恢复后发送 recovery；原始异常和用户/策略内容只留在数据库。Data Worker 即时投递，Data Scheduler 每 5 分钟唤醒到期重试，耗尽后设置中心显示失败；API、Scheduler、前端和数据库均不返回 endpoint 或 secret。
- 研究工作台已使用 CodeMirror 6 编辑 Python，并用 ECharts SVG 展示策略/正式基准累计收益、水下回撤、交易点位、市场暴露、月度热力图、参数候选和 walk-forward 成本压力。浏览器真实运行已验证编辑、图表和已晋级策略暂停/恢复闭环。
- 新创建的旧引擎 `BacktestRun` 已记录用户归属，列表、详情、权益、交易和报告按当前用户隔离；迁移前无所有者记录仅作为只读公共兼容数据。`GET /research/history` 已提供旧引擎与 `ResearchRun` 的统一查询视图，底层模型仍保持显式类型边界。
- 永久证券标识已贯穿市场核心事实、正式研究快照、订单草稿、执行订单、成交和持仓；信号、自选股、新闻关联等次级领域仍主要保留裸 `market + symbol`，尚未完成所有外围表迁移。
- A 股证券主数据已通过 TuShare `stock_basic` 覆盖上市、退市、暂停上市和过会状态，保存明确退市日期并关闭 ticker 有效期；冲突或不完整生命周期事实失败关闭，已退市证券不能被普通同步复活。工作日 06:30 自动刷新已进入 Data Scheduler，证券详情和研究画像显示中文生命周期状态；桌面与 `390×844` Chrome 已完成无横向溢出验收。
- 公司行动已有 TuShare provider、不可变版本、查询 API、基础质量检查、账户 entitlement、模拟现金/送转/整股并股账本、券商实际结算匹配、权威代码变更/现金终止结算和 raw 事件回测；标准事件回测可自动或显式冻结完整区间的 research Snapshot，经 DuckDB/热投影双读后把具体事件行交给账本，Pipeline 可反查回测消费者。`raw/qfq/hfq` 转换契约及前端核对视图已落地。遗留 IBKR Flex/富途 OpenD adapter 只作为离线历史迁移入口；QMT（miniQMT）和 PTrade 原生公司行动 adapter、AKShare 交叉校验及跨市场税费仍待接入。
- 日线引擎目前以“开盘决策/开盘成交”和“收盘信号/次日开盘成交”为固定个人中低频模型，尚未模拟盘中分钟路径、集合竞价成交不确定性、涨跌停排队、停牌和部分成交；需要更细粒度策略时必须进入后续事件引擎，不得用日 K 猜测盘中路径。

### 交易与安全

- 目标组合、再平衡、`InvestmentPolicy` 和版本化 `RiskBudget` 的 simulated 纵向链路已可用，逐项费用与滑点已贯通订单预占、部分成交、现金账本和回测，活动订单净额、版本化建议调整、多策略目标贡献、原子批量审批、同币种多账户资金分配、目标协方差风险、流动性退出天数、行业/币种与价格风格因子暴露，以及带正式停复牌数据的提交时市场状态复核均已进入主链。
- 当前已对 submitted / `partially_filled` / `cancel_pending` 活动订单执行可证明的 pending-order netting；draft、`risk_checked`、`approved` 或迁移前没有预占证据的旧订单仍保守阻断。paper 逐笔成交、撤单/拒单回报、两阶段撤单、乱序持久化与自动重放、冲突安全阻断、连接级回调验签、密钥轮换和幂等事件摄取已具备通用领域边界；QMT（miniQMT）与 PTrade 已有只读 agent 安全控制面，但原生 SDK bridge 和交易写入仍未实现。
- 当前再平衡优先使用目标日及以前的正式日线收盘价，缺失时才回退持仓最新价并进入需关注；订单提交复核已具备 TuShare point-in-time 状态和同交易日 fail-closed 门禁。生产使用前仍需补齐实时/收盘估值时点、跨源停复牌校验和针对连续调度失败的外部告警。
- 再平衡估值、流动性、交易日历、停复牌、复权因子和公司行动均冻结 production Snapshot，订单草稿继承同一组版本；手工订单在预检查时按实际两根价格证据窗口绑定参考事件产品。交易价格始终使用原始可执行价格，公司行动只通过正式账本生效。建议批准/转单与订单批准/production 提交会重放冻结查询；任一双读漂移或 Release 换代都会要求重新计算或重新风控。
- 公司行动对 simulated 账户可自动入账；paper/真实券商账户先记录 `awaiting_broker` 预期，再由受审账单实际值结算。通用 CSV 与遗留 IBKR/Futu 文件入口仅用于历史事实迁移；QMT（miniQMT）和 PTrade 的实时公司行动证据仍需独立 adapter，任何内部预期都不能冒充真实到账。
- 真实交易供应商白名单仅包含 QMT（miniQMT）与 PTrade。仓库现存 IBKR connector 和换汇代码属于待清理遗留实现，不进入发布、部署、准入或后续扩展。
- 真实券商登录/交易凭证已实现每凭证数据密钥的 AES-256-GCM 信封加密、掩码、凭证版本、主密钥双版本重包裹和吊销清密文；API 不提供明文/密文读取，Research Worker/Scheduler 不持有主密钥。目标 secret manager、生产 key ceremony 和具体 connector 消费仍需现场接入。
- 真实账户映射、已验签快照接入、立即对账、定时新鲜度复核、成交/费用账单核销和差异人工处置的通用领域边界已实现；QMT（miniQMT）和 PTrade agent 已实现独立 token、账户白名单、SDK 登录与覆盖证据门禁并可对接现有主动补拉协议。原生 SDK bridge、受控 Windows 主机、真实账户快照、订单写入与回报接入仍未完成，默认 provider 会返回不可用。
- 影子观察、正式市场日历 20 日证据、账户级 L2 准入、策略/标的/金额/时段/到期门禁和立即吊销的系统门已实现。两类白名单 connector 均未积累现场证据，production 必须保持关闭。

### 绩效与复盘

- 日度总收益已可从正式收盘价、每日不可变账户/持仓/批次快照、成交和资金流水自动重建，相同输入幂等复用，账本或行情修订后形成递增代次。
- 日度重建默认冻结当时最新的日 K、复权因子和公司行动 `production` Snapshot/Release。DuckDB 读取的每证券最近两条原始收盘价，以及同窗口点时复权/公司行动版本，分别与兼容热投影做规范化 hash 双读；任一不一致时失败关闭。绩效记录、输入哈希、复盘界面和 Pipeline 反向血缘保留三类实际引用；历史日 K可显式复用当时的 production Snapshot。
- 逐标的净盈亏和 FIFO 持仓批次的跨日策略来源贡献已进入复盘界面；卖出实现（日度前收盘基准）与批次实现盈亏均不等同于券商或税务报表。
- 投资政策可版本化冻结绩效基准；复盘工作台已支持 1 月、3 月、今年、1 年和全部区间的 TWR、年化收益/波动、最大/当前回撤、基准/超额收益、跟踪误差和信息比率，并用组合/基准曲线及水下回撤表达关键时间序列。
- 区间分析已增加 Modified Dietz、真实日内现金流 XIRR、最大回撤恢复期、当前水下持续时间、月度收益矩阵、最佳/最差单日、上涨日占比和前 5 上涨日集中度。XIRR 逐笔冻结本位币金额、实际/估计时间和 FX 证据；旧日期级流水按中点估计并降级，多解时不返回任选结果。
- 区间市场/行业金额归因已从 `ready` 日度逐证券账本确定性聚合，展示净盈亏、费用、覆盖交易日/标的和绝对盈亏活动占比；行业缺失明确归入“未分类”，不事后回写。
- Brinson-Fachler 与持有期因子绩效归因均包含在 `performance-review-v7`。Brinson 按每日当时可知的正式基准权重、同源复权行情、正式一级行业分类和组合实际期初权重拆分配置/选择/交互效应；因子归因按当日有效风险预算和不可变发布版因子/行业收益解释 TWR。两者分别用 Carino 链接对账主动收益或组合收益，覆盖缺口均显式保留为未解释项。
- 区间分析仅纳入 `ready` 记录；未配置基准、基准行情缺口、相邻权益不连续或旧记录被排除时显式返回 `partial` findings。当前按区间结束日有效政策选择一个基准回看，不把多次政策变更拼成无解释的混合基准。
- 新成交和多策略目标可持续保留 lot 身份；迁移/外部同步的历史持仓缺少可证明来源时仍归入 `unassigned_import` / `unassigned_position`。行业/市场结果是金额归因，因子结果解释组合收益，Brinson 结果解释相对基准的主动收益，三者不会混用口径。
- 迁移前券商历史账单可通过统一 CSV 受审导入：系统保存文件和逐行哈希，按历史 ticker 解析永久身份，核对逐日现金、完整持仓、成交与外部本金流守恒，再原子生成历史成交/现金证据和不可变账本快照。应用不改写当前账户或持仓；缺少策略来源的持仓继续明确归入 `unassigned_import`。
- `0052` 起收盘任务会先保存每日账户、持仓和批次快照；`0053` 起快照同时冻结外币的当期/前期 FX record、汇率日期与换算方式。已有精确日期快照的历史绩效可安全重建，没有快照则明确拒绝。迁移前日期不能从当前持仓或当前汇率回填，只能使用经审查的外部历史事实。
- 日度绩效 `close-to-close-lot-ledger-v8` 已把公司行动现金、证券和终止结算事件纳入逐标的/FIFO 归因，并冻结复权因子和公司行动数据产品证据。估值严格保持“原始收盘价 + 不可变公司行动账本”，复权因子不二次调价、公司行动源事实不二次入账；股息及证券处置款不再作为 deposit/withdrawal 污染外部本金流。终止日无行情时只允许使用终止前最后一笔官方收盘价，本位币核算继续单独识别现金汇兑损益。区间分析 `v4` 提供币种归因，并保留市场/行业只解释证券盈亏的边界。
- 当前加权多因子模型已覆盖 TuShare A 股行业、正式市场国家、点时 ROE 盈利能力和资产负债率杠杆控制、对角特异风险、持有期因子/分类贡献归因、Brinson-Fachler 主动收益归因和优化器行业/因子相对中性约束；申万时点行业、正式授权 GICS provider/导入、ETF 指数代理穿透、ETF 正式组合/定期报告/PCF 受控导入与实际持仓优先穿透、Qlib 原生 DatasetH/Recorder 研究、跨币种 simulated、历史券商账单受审导入、固定权重历史尾部风险、双引擎前瞻情景、真实日内现金流 XIRR、策略健康周期处置和外部告警也已落地。ETF 发行人/交易所/SEC 自动下载解析、券商特定税务 lot 和 QMT（miniQMT）/PTrade 真实换汇尚未完成；目标环境也需提供真实 GICS 订阅交付和告警 endpoint/secret。

### 运维

- 备份 manifest 尚未聚合到系统状态页。
- 恢复演练记录需要形成稳定留存机制。
- staging/production 的真实环境、registry、S3 bucket、TLS 和监控告警仍需按部署现场验收；本机 production API/Web 非 root、只读根和 Sandbox Gateway 强隔离演练不能替代目标基础设施验收。
- 当前 `npm audit --omit=dev` 仍报告 Babel/Vite/esbuild/PostCSS/Next 构建链 advisory，其中部分在现有主版本没有直接修复；不能使用 `--force` 盲目升级，需在独立依赖升级切片中完成 Next/Vite 兼容评估、全量回归和生产镜像复验。

## 接手检查

从仓库根目录执行：

```bash
git status --short --branch
git log --oneline --decorate -8
./scripts/wealth-quant development config
```

若工作区存在未提交内容，先确认归属，不回退或覆盖用户改动。然后依次阅读：

1. [产品边界](../overview/product-boundaries.md)
2. [系统架构](../overview/system-architecture.md)
3. 本文
4. [路线图](roadmap.md)
5. 当前任务对应的运行手册或参考文档
6. [测试指南](../development/testing.md)

## 状态更新标准

能力只有在代码、迁移、测试、操作说明和安全边界一致后才能从“进行中”改为“已稳定”。测试通过但缺少迁移、恢复或权限控制时，不得仅凭页面可用宣称完成。
