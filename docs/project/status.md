# 当前代码状态

类型：当前事实
状态：本期开发已结束，核心源码开发验收通过，非开发发布未验收
最后核验：2026-11-25（OS-P01 至 OS-P08 开发结项）
权威范围：当前仓库已经实现的能力、可用入口和明确缺口

43 个核心轮均有开发验收证据。20 个扩展轮中，P05 和 P07 的 18 轮已通过开发验收。P06-S03 连续模拟及 P08-S04 AI 延期。生产环境无法测试，S07 与 S08 的正式验收条件保留供将来发布。各阶段结论见[收尾总表](wealth-os-development-plan.md#44-全阶段收尾)和[复验与交接](wealth-os-development-plan.md#14-收尾交接与复验顺序)。

## 阶段与轮次验收

**V5.0 金融对象与回测版本追溯已接入。** 证券目录可区分股票、ETF 与指数并查询历史行业归属。固定回测可查看和下载冻结版本链，交易优势研究保留原生估计和未验证字段的空值。[第十九篇开发记录](wealth-os-development-plan.md#第十九篇wealth-os-与-wealthquant-技术架构)

**V5.0 个人研究训练已接入投资研究。** 可按 A–F 管理 T1–T6 成果，从完整历史候选母集抽取匿名案例，先冻结判断再解封行情与成交，在复盘中分记方法、执行与正常亏损。当前历史案例覆盖取决于已导入的固定回放。[第十八篇开发记录](wealth-os-development-plan.md#第十八篇个人专业能力与训练体系)

**V5.0 日常研究工作台已接入投资研究。** 可按盘前、盘中、盘后和周月季登记结论，核对 A–F 路由，管理唯一主策略的机会证据卡，并追溯审核、纸面持有和归因。成熟策略和真实前向样本仍需独立认证。[第十七篇开发记录](wealth-os-development-plan.md#第十七篇日常交易研究与决策流程)

**V5.0 回测验证与策略认证已接入策略版本。** 可预注册冻结区间与阈值，复核滚动样本外、最终保留、前向及八项硬审查。现有受管归档时长有限，真实长窗组合及前向样本仍待取得。[第十六篇开发记录](wealth-os-development-plan.md#第十六篇回测实证验证与策略认证)

**V5.0 组合风控模拟已接入风险管理。** 可引用本人固定估值或导入研究底稿，复核五层否决、ETF 与直接持仓的共同暴露、压力损失及整手模拟数量。真实时点的成分、净值和执行证据仍需核验。[第十五篇开发记录](wealth-os-development-plan.md#第十五篇组合管理与系统性风控)

**V5.0 退出机制与动态利润保护已接入。** 在已有模拟成交的持有研究下，可对照 X1–X4、逐日查看 H0–H4、上一期保护线与 PGR，复核组合回撤，并在确认清仓后关联新假设。真实策略退出优势待实证。[第十四篇开发记录](wealth-os-development-plan.md#第十四篇退出机制与动态利润保护)

**V5.0 右侧确认与多周期持有已接入研究项目。** 支持三个时钟、成交后 MFE／MAE、分窗条件收益和四组成本后退出对照。真实时点来源及参数优势仍待实证。[第十三篇开发记录](wealth-os-development-plan.md#第十三篇右侧确认与多周期持有)

**V5.0 量化与主观融合已接入研究项目。** 支持四类证据、五层审核、历史盲测与前向纸面判断，以及同一母集上的 Q／QH／H 比较。实际量化快照、成交和独立账户资料仍需提供。[第十二篇开发记录](wealth-os-development-plan.md#第十二篇量化与主观研究融合)

**V5.0 因子卡片与交易优势研究已接入。** 支持五类变量、冻结样本外因子检验、聚类条件净收益、健康度和共同资金账本复核。实际行情及成交资料须关联可用项目证据后导入；真实独立复现、前向验证与策略认证仍待完成。[第十一篇开发记录](wealth-os-development-plan.md#第十一篇统一因子库与交易优势引擎)

**V5.0 情绪周期与短线事件已接入研究假设。** 支持 F1、F2 的历史限价分组、可知情绪阶段、事件扩散、分钟纸面订单及隔夜对照。真实历史排队材料和独立验证仍待完成。[第十篇开发记录](wealth-os-development-plan.md#第十篇情绪周期与短线事件)

**V5.0 个股残差反转与事件冲击修复已接入研究假设。** 支持 E1、E2 的负残差分窗、事前事件审核、右侧确认、保护退出及共享资金成本后回放。真实历史与样本外、前向验证仍待完成。[第九篇开发记录](wealth-os-development-plan.md#第九篇个股过度反应与残差反转)

**V5.0 宽基和行业超跌修复已接入研究假设。** 支持 D1、D2 独立的历史母集、PH0–PH3、次开盘 ETF 回放、成本后对照与保护退出。真实历史数据覆盖及独立的样本外、前向验证仍待完成。[第八篇开发记录](wealth-os-development-plan.md#第八篇市场与行业超跌修复)

**V5.0 主线龙头与残差动量已接入研究假设。** 支持市场及行业残差、C1–C3 冻结信号、2／3 日反馈和独立事件成本后回放。全市场时点数据装配与正式实证验证仍待完成。[第七篇开发记录](wealth-os-development-plan.md#第七篇主线龙头与残差动量)

**V5.0 行业 ETF 轮动已接入研究假设。** 同一截面可比较 B-V0 至 B-V6，并核对历史指数映射、ETF 过滤、排名缓冲和退出依据。可导入固定资料进行成本后回放，正式历史验证仍需逐时点行业、指数、ETF 和因子数据。[第六篇开发记录](wealth-os-development-plan.md#第六篇行业-etf-趋势轮动)

**V5.0 A1 与 A2 已接入研究假设。** 研究项目可冻结 A1 首次公告与 SUE、相对收益及模拟会话，或登记 A2 产业传导链、反方证据、右侧确认和退出条件。策略目录提供产业重估情景。全市场数据装配、长窗口成交回测与前向验证仍待完成。[第五篇开发记录](wealth-os-development-plan.md#第五篇基本面重估与产业趋势)

**V5.0 市场环境与五层路由已接入。** 收盘状态独立维护 M1–M6、确认与风险覆盖。策略路由回读适配矩阵、版本证据和未齐门槛，并保留已有模拟持仓的独立核对入口。[V5.0 开发记录](wealth-os-development-plan.md#os-p09-wealthatlas-v50-实证交易研究)

**V5.0 策略研究路由已接入量化分析。** A1–F2 可随固定策略版本登记适用市场。路由根据已确认收盘状态、独立风险事实、实证复核和两段归档回测决定进入研究复核或现金观察，并回链持仓、人工决定和归因入口。[V5.0 开发记录](wealth-os-development-plan.md#os-p09-wealthatlas-v50-实证交易研究)

**V5.0 A 股研究证据已接入研究中心。** 四层证据可分级筛选。研究假设可冻结样本外或前向验证方案，最高层结论按授权归档行情、策略制品、参数和实际信号时间复核。当前归档入口覆盖单只沪市主板股票及短交易窗口。[V5.0 开发记录](wealth-os-development-plan.md#os-p09-wealthatlas-v50-实证交易研究)

**V5.0 策略实证复核已接入策略目录。** 固定策略版本可记录 A–F 策略类型、四项验证的独立研究结论与人工处置；结论失效、来源撤回或制品校验失败后暂停候选资格。六类策略的信号规则、组合协同和真实收益验证仍是后续研究与工程范围。[V5.0 开发计划](wealth-os-development-plan.md#os-p09-wealthatlas-v50-实证交易研究)

**OS-P08 本地收尾已完成。** 已对当前 WealthQuant 源码重建并验证内部发布包，修正部署入口和角色准入。正式交付仍需处理 WealthQuant 核心依赖契约、G01 及目标环境运行时。可选 AI 等待独立服务交付。[阶段收尾](wealth-os-p08-closeout.md)

**OS-P08-S08 已复验核心源码环境并核对 42 个前置轮次。** Chrome 重新走通运行提交、因子与策略报告、权限及回测，并复验风险提交表单的键盘焦点修复。S07 准入仍是以后正式交付的前置。[核心交付验收](wealth-os-core-delivery.md)

**OS-P08-S07 部署升级与回滚已通过本机 Schema 升级与隔离恢复演练。** 部署前置门禁已接入。非开发验收仍等待 G01、不可变镜像运行时接线及目标环境证据。[部署升级与回滚验收](wealth-os-release-rollback-acceptance.md)

**OS-P08-S06 备份与恢复已通过本机源码开发验收。** PostgreSQL 与四个本地目录从同一停写窗口恢复。固定数据和结果回读一致，因子投影重建与平台 Worker 重跑通过。[备份与恢复验收](wealth-os-runtime-backup-acceptance.md)

**OS-P08-S05 性能与资源已通过本机源码开发验收。** 固定预览、因子及回测明细满足本轮读取预算，四条混合运行在两槽限制内排队完成。[性能与资源验收](wealth-os-performance-acceptance.md)

**OS-P08-S04 AI 候选闭环等待 WealthAgent release。** 已验收 AI 关闭时的固定策略执行和报告下载。[AI 准入复核](wealth-os-ai-candidate-admission.md)

**OS-P08-S03 报告与授权导出已通过源码开发验收。** 固定因子、策略报告和 JSON 下载使用同一保存引用。下载重新核对当前来源权限。[报告与授权导出验收](wealth-os-run-reports.md)

**OS-P08-S02 运行待办与检索已通过源码开发验收。** 本人失败可从待办进入原控制台重试，原失败仍可查阅。周期异常回到原计划，检索按来源权限投影运行和保存结果。[待办与检索验收](wealth-os-run-tasks.md)

**OS-P08-S01 运行工作台已通过源码开发验收。** 首页汇总运行健康、授权因子与策略结果、近期失败和启用计划的周期异常，回链原记录。[工作台验收](wealth-os-run-workbench.md)

**OS-P07 十二轮已完成源码开发收尾。** 同一合成 CNY 账户走通研究、估值、风险、建议、决定、核验及复盘。收尾复验覆盖并发追加复核、撤回后成交偏差、窄屏取消和历史回链。[阶段收尾](wealth-os-p07-closeout.md)

**OS-P07-S11 结果核验与复盘已接入。** 本人可关联已确认成交、记录执行差异、复盘及改进行动，冲销后保留历史核验并允许追加复核。[结果核验与复盘](wealth-os-decision-outcomes.md)

**OS-P07-S10 正式人工决定已接入。** 本人可冻结已核对证据，记录接受、拒绝或推迟的理由，回查取代链与撤回履历。[正式决定与复验](wealth-os-investment-decisions.md)

**OS-P07-S09 调整建议已完成源码开发验收。** 从同一冻结组合生成两组换手约束候选，展示风险、估算成本及约束失败原因。[调整建议与复验](wealth-os-adjustment-proposals.md)

**OS-P07-S08 风险解释与处置已完成源码开发验收。** 同一冻结估值可查询权重暴露、固定风险运行、业务阈值和人工例外。[风险解释与复验](wealth-os-portfolio-risk.md)

**OS-P07-S07 绩效与归因已完成源码开发验收。** 组合工作区可按连续确认账单查询修正迪茨收益、同区间价格基准、证券损益、股息与费用。[区间绩效与复验](wealth-os-portfolio-performance.md)

**OS-P07-S06 冻结组合输入与估值已完成源码开发验收。** 估值回执冻结已确认账本、精确日收盘价版本及同币种汇率口径，按固定时点展示并回链。[估值与复验](wealth-os-portfolio-valuation.md)

**OS-P07-S05 外部事实与对账已完成源码开发验收。** 真实账户可上传本币离线账单，核对期初、费用和股息差异，确认后追加账本事实，冲销保留原回执并恢复原账本。[验收记录](wealth-os-external-facts.md)

**OS-P07-S04 真实组合基线已完成源码开发验收。** 真实账户可按凭据登记期初余额、持仓及成本批次，修正时保留原版本和现金流水。模拟订单不能使用真实账户，保存研究目标不改实仓。S05 已使用其期初和开放批次做离线对账。[验收记录](wealth-os-portfolio-opening.md)

**OS-P07-S03 研究结论与事件候选已完成源码开发验收。** 结论按版本固定关联正反证据和假设，支持人工批准、拒绝、取代和记录失效。事件候选区分来源事实与人工研判，须明确复核。S04 已独立接通真实账本基线。[验收记录](wealth-os-research-synthesis.md)

**OS-P07-S02 证据与假设已完成源码开发验收。** 项目记录支持与反对证据，区分事实、推论和观点。假设有检验期限和证伪条件，证伪与取代保留原版本、依据和处置时间。S03 已沿用其证据与假设版本身份。[验收记录](wealth-os-research-judgments.md)

**OS-P07-S01 研究项目与材料引用已完成源码开发验收。** 本人项目可登记关注对象、外部材料定位和固定因子、策略或回测结果。材料可得时间、授权失效和撤回保留原引用及历史。S02 已沿用项目与引用身份。[验收记录](wealth-os-research-projects.md)

**OS-P06 核心轮次已完成源码开发收尾。** 已验收多计划日调度、通知及人工补跑。收尾修复了晚于时窗的休市证据掩盖错过的问题，并用 WealthQuant 公开发布的采集时点日历重放真实配置。S03 连续模拟仍受 SIM-G01 阻断。[收尾记录](wealth-os-p06-closeout.md)

**OS-P06-S05 周期恢复演练通过源码开发验收。** 隔离环境验证了执行中切换配置、Worker 失联、制品损坏、投影故障和计划暂停。关联运行保留原快照与结果身份，重复投递和恢复操作未重复写入业务记录。[本轮验收](wealth-os-automation-recovery-rehearsal.md)

**OS-P06-S04 周期异常与通知通过源码开发验收。** 运行计划内可查看固定输入过期、错过、连续失败和结果不可用，回链原触发和运行控制台。[本轮验收](wealth-os-automation-notices.md)

**OS-P06-S03 连续模拟尚未准入。** WealthQuant 已验证同批输入的账户恢复，新增下一批信号或会话无法继承父账户状态。SIM-G01 仅阻断连续模拟。[准入复核](wealth-os-continuous-simulation.md)

**OS-P06-S02 调度与补跑已完成源码开发验收。** 周期触发在同一计划与计划日下去重，沿用 ProgramRun 发件箱和平台 Worker。策略目录可查触发原因、显式补跑并回读原始结果。补跑保留原计划日与错过证据，运行采用实际逻辑时间。[本轮验收](wealth-os-automation-scheduling.md)

**OS-P06-S01 运行计划已完成源码开发验收。** 可从固定策略申请登记计算计划，设定交易日历、时窗、资源预算及人工启停。就绪预检返回计算请求，休市或证据不足时停止。[本轮验收](wealth-os-automation-plans.md)

**OS-P05 六轮已完成源码开发验收。** 原平台 Worker 验证了固定训练、预测、比较、人工采用、策略计算与回滚。阶段收尾补齐真实归档回放，修复两条 API 阻断和 npm 风险门禁。[阶段收尾](wealth-os-model-closeout.md)

**OS-P05-S05 人工采用与回滚已通过源码开发验收。** 策略版本保存独立人工决定，固定申请可引用一份明确的模型和预测。同一平台 Worker 已验证回滚基线的固定预测消费。S06 已复验模型调用与回滚。[本轮验收](wealth-os-model-adoption.md)

**OS-P05-S04 实验比较已通过源码开发验收。** 可比较本人两条固定开发验证，核对窗口、指标与技术证据。不同口径保留各自结果，比较历史独立保存。S05 已接入人工采用。[本轮验收](wealth-os-model-comparison.md)

**OS-P05-S03 验证与可靠度展示已通过开发验收。** 可从固定基线发起独立验证，回读时间窗、公开标签隔离证据和逐会话 Rank IC。完整可靠度明确标记为证据不足。S04 已接入固定开发验证对照。[本轮验收](wealth-os-model-validation.md)

**OS-P05-S02 基线训练与预测已通过开发验收。** 原 ProgramRun 和平台 Worker 按冻结实验拟合 Ridge，保存模型和验证期预测制品。控制台可回读、取消重试和修复展示。S03 已接入独立开发验证。[本轮验收](wealth-os-model-baseline.md)

**OS-P05-S01 实验与训练规格已完成。** 「实验与回测」可选择本人固定 Dataset，使用 WealthQuant 内置 Ridge 预检训练、验证和锁定测试区间，保存和回读实验规格。S02 已接入基线训练与预测。[本轮验收](wealth-os-model-experiments.md)

**OS-P04 八轮已通过开发验收。** S08 使用已授权的固定未复权行情，走通策略执行、模拟回测、比较、人工复核及取消重试。[阶段验收](wealth-os-strategy-mvp-acceptance.md)

**OS-P04-S07 策略比较与人工复核已完成。** 程序运行页核对两份固定回测的条件与原生指标，保存人工结论和审计。[本轮验收](wealth-os-strategy-comparison.md)

**OS-P04-S06 回测明细与解释已完成。** 原生持仓、现金、模拟成交、费用、规则和账本证据支持分页与逐行回链。[本轮验收](wealth-os-backtest-details.md)

**OS-P04-S05 回测总览图表已完成。** 运行控制台从同一原生制品回读净值、回撤和收益风险摘要，支持会话区间查看。[本轮验收](wealth-os-backtest-overview.md)

**OS-P04-S04 发起固定回测已完成。** 本人策略信号可用固定合成行情发起模拟回测，回读同一原生制品保存的成交、成本和期末持仓。[本轮验收](wealth-os-fixed-backtest.md)

**OS-P04-S03 策略执行结果已完成。** 已登记的固定申请可进入原 ProgramRun 和平台 Worker，在运行控制台读回 WealthQuant 技术状态、信号、目标值和保存证据。[本轮验收](wealth-os-strategy-runs.md)

**OS-P04-S02 执行配置与申请已完成。** 策略目录可从本人固定版本和 Dataset 预检参数、时点、种子和只读组合上下文，保存申请并按同一摘要回读。[本轮验收](wealth-os-strategy-applications.md)

**OS-P04-S01 策略目录与版本已完成。** 可登记已验真的受管 Python 策略制品，回读固定入口、参数和 Dataset 槽位，管理本人版本的启停。[本轮验收](wealth-os-strategy-directory.md)

**OS-P03 因子工作台已完成开发验收。** S07 用真实 1 日双因子和合成 5 日黄金验证从目录、冻结输入、固定评估、诊断和比较到授权 JSON 下载。[阶段验收](wealth-os-factor-workbench-acceptance.md)

**OS-P03-S06 因子比较与筛选已完成。** 两条固定评估经授权与验真后逐项检查可比性。已验证同一真实 Dataset 的两因子比较、筛选与研究判断回读，以及 S05 历史反例。S07 已验证筛选后的授权下载。[本轮验收](wealth-os-factor-comparison.md)

**OS-P03-S05 分组收益与局限已完成。** 固定评估与历史运行可读取同一制品的分组毛收益、多空差、单调性和缺失明细，显示样本和费用边界。真实 1 日与合成 5 日制品通过验收。S06 已沿用同一制品开展比较。[本轮验收](wealth-os-factor-group-returns.md)

**OS-P03-S04 预测有效性展示已完成。** 因子详情和历史运行可按单次已保存评估查看 IC、Rank IC、ICIR、日期切片以及库侧排除原因。真实 1 日和合成 5 日制品验收通过，保留数值零与空值。S05 已在同一制品上接入分组收益展示。[本轮验收](wealth-os-factor-predictive-diagnostics.md)

**OS-P03-S03 因子值与覆盖展示已完成。** 因子详情读取已有固定 Dataset，展示原值分布、日期与证券切片、可知时间、缺失明细和公共覆盖。已用 S02 同一真实 Dataset 及独立缺失区间验收。S04 已复用该样本及覆盖证据。[本轮验收](wealth-os-factor-values.md)

**OS-P03-S02 固定因子评估已完成。** 因子详情从本人保存的 Dataset 发起评估，由平台 Worker 核验固定来源后调用 WealthQuant。已验证真实二证券、1 日复权收益、受管保存与授权回读。S03 已承接同一 Dataset 的因子值与覆盖展示。[本轮验收](wealth-os-fixed-factor-evaluation.md)

**OS-P03-S01 因子目录与详情已完成。** 「量化分析 → 因子目录」读取当前源码公开元数据，支持搜索、筛选、分页和详情深链，显示参数、频率、单位及依赖。目录中的自动评估能力声明与指定输入的实际就绪分别核验。S02 已承接固定输入的评估提交。[本轮验收](wealth-os-factor-catalog.md)

OS-P02-S04 已[补全固定 Dataset 消费闭环](wealth-os-fixed-dataset-completion.md)：在用户授权下补齐 WealthQuant 固定版本/跨目录搬移/历史公共契约；WealthOS 冻结实际依赖组，通过唯一 Gateway、同一 ProgramRun/Worker/沙箱创建、选择、保存和恢复 Dataset。0136 只增加宿主引用，旧配置不改写。真实日行情、复权、每日指标和日历组成 explicit/三特征/一标签样本；公共 Python 与 Worker 身份及数值一致。验证与精确限制见[机器记录](wealth-os-fixed-dataset-completion-evidence.json)。**S04 消费范围完成；S05 补全及未验边界见下文**，research/deployable 的额外依赖和因子输入仍独立准入。

OS-P02-S05 已[补齐公共就绪与实际输入验证](wealth-os-input-readiness-completion.md)：v3 冻结公共策略，唯一 Gateway 原样投影逐年逐特征质量、排除、阻断和完整有界来源链；同一 Worker 以只读 Dataset 执行 `dataset.check`，API/Worker 双重门禁，0137 只为本人实际消费索引增加查询索引。真实三特征标准策略通过，完整历史策略拒绝，新输入恢复与旧身份分离。最终自动化、Chrome 结果和轮次完成状态见[机器记录](wealth-os-input-readiness-completion-evidence.json)；**S05 已完成。** 无头 Chrome 已通过双视口、真实 Worker、历史阻断、归档恢复和权限切换。

**OS-P02 的 S01 至 S06 均已通过开发验收。** S06 用 TuShare 真实复权因子修订验证相同主行情下的独立授权引用、精确依赖绑定、同一 Worker 构建与就绪、无头 Chrome 双视口及故障恢复。早先同值报价的记录保留其原验收用途。[阶段验收](wealth-os-p02-acceptance.md) [机器证据](wealth-os-p02-acceptance-evidence.json)

OS-P02-S03 已完成[有限离线数据准备](wealth-os-data-preparation.md)：标准数据页选择 TuShare 已归档 daily_prices、少量证券与单月日期，由同一 ProgramRun/平台 Worker/无网络沙箱调用公共 RawReadPlan/publish，冻结计划可恢复，结果与授权引用同事务登记并在 S02 页面回读。0134 仅补受管 workspace_key；来源、权限与共享意图受控，不复制算法或技术 writer。验证与未验证边界见[本轮机器证据](wealth-os-data-preparation-evidence.json)。S04 已通过明确计划组成依赖组并补全 Dataset 闭环。在线采集、真实账号、PIT 数据桥接与非开发发布未验收。

OS-P02-S01 已完成[来源与能力目录](wealth-os-source-capability-catalog.md)：唯一 Gateway 消费当前
provider/标准 schema 元数据，展示 TuShare 的 35 类标准数据、116 个原始接口及 AKShare 的 3 个补充接口，
按公共声明显示字段与单位。依赖、配置、执行准入和健康分别表达；只读权限、未接通调用失败关闭及
真实 Chrome 双视口/错误恢复/键盘验收见[本轮机器记录](wealth-os-source-capability-catalog-evidence.json)。
S03 至 S06 已完成有限归档准备、固定 Dataset、就绪和真实修订恢复。[P02 阶段验收](wealth-os-p02-acceptance.md)
本轮未开放真实来源采集、在线探测或 DataVersion 准备，不改 S10 历史证据或 wheel 发布依赖。

OS-P01-S10 已完成开发范围的[源码运行时验收](wealth-os-source-runtime.md)：唯一 Gateway、ProgramRun/Worker
已迁到相邻 WealthQuant editable 源码身份，M6.15/M6.17 与关联 M6.18A/B 旧断言完成迁移；
真实 Chrome 提交、执行、读取、取消/重试和投影修复通过。当前证据见[机器记录](wealth-os-source-runtime-evidence.json)。
其后来源目录已由 P02-S01 承接。既有 wheel 及此前部分完成记录保留为历史，以下同名轮次旧描述以当前轮次和源码验收为准。
正式发布的当前状态见[开发计划](wealth-os-development-plan.md#14-收尾交接与复验顺序)。

## 新版开发基线

开发依赖策略已按用户更正为[直接消费 WealthQuant 源码](../development/local-development.md)。
`infra/quant-development` 从 API 声明生成依赖并独立锁定，editable 加载相邻 `src/wealth_quant`；
development 的 API/Worker/Scheduler 统一使用该装配与只读源码挂载。实际导入和黄金风险样本见[源码开发证据](wealth-os-source-development-evidence.json)。
缺少发布包不再阻断开发，G01 移到首次非开发发布；旧 wheel 证据保留历史身份。
ProgramRun 目录、隔离入口与 Worker 已迁到源码身份；源码环境中的 Gateway 类型检查通过，
旧端口以明确不可用处置，不要求库恢复旧接口。M6.15/M6.17 及关联数据/来源断言完成迁移。
当前风险运行闭环、资源故障、中断恢复和 Chrome 验收见 S10 新证据；此前仅模块导入/单样本的装配记录保留历史身份。
`apps/api` a6 vendor/锁仅作既有发布基线，当前 test 镜像与 API 门禁使用源码开发锁。
不可变发布交付和 npm audit 风险仍单独约束首次非开发发布，不阻断 P02 开发。

OS-P01-S09 已实现[基本运行控制台](wealth-os-run-console.md)：`/tasks/runs` 接本人有界列表、深链详情、
冻结输入/环境、真实阶段与耗时、关联 attempt 的脱敏宿主事件，以及提交、取消、新建重试和原引用读取/投影修复。
列表和事件通过同一 ProgramRun 仓储分页，沿用唯一 Gateway 与平台 Worker；新增 `20261024_0132` 索引迁移只在临时库验收。
S09 当时未切换默认依赖或迁移现有库；后续 S10 已按源码身份重验，非开发发布仍单独受准入约束。

OS-P01-S08 已实现[重试与中断恢复](wealth-os-run-recovery.md)：在既有平台 Worker 上处理失联接管、
重复投递、有限重跑、本人终态新建重试与原引用投影修复。S07 固定字节可经公共 reader 验真后关联，
没有持久结果时按冻结输入、新 attempt 与预算重跑；不声称算法断点续算，不改写终态。
新增迁移只在临时数据库验证；默认依赖与现有开发服务未切换，S09 已接通基本运行页面。

OS-P01-S07 已实现[结果保存与有界访问](wealth-os-result-storage.md)：可选长期保存、公共制品引用、
受控 I/O 容器、本人有界读取和固定黄金样本均保留；其原始证据和字节供 S08 恢复验收，不覆写历史快照。

OS-P01-S06 已实现[进程隔离与资源控制](wealth-os-process-isolation.md)：现有风险 Worker 使用固定 Linux arm64
受限容器，提供独立 tmpfs、只读挂载、无网络、CPU/内存/进程/输出上限及同 daemon 两槽位并发。
新增本人取消接口，取消请求与确认退出分开记录；Worker 丢失后仍有容器内期限并由租约维护回收。
真实资源故障矩阵和 HTTP/Worker/容器黄金样本通过。没有生产装配、依赖切换或真实数据库迁移；后续结果保存与恢复已分别由 S07/S08 补齐。

OS-P01-S05 已接通[队列与 Worker 调用](wealth-os-worker-execution.md)：复用平台 Celery/dispatcher，
事务发件箱登记与重投、CAS 认领、lease 心跳/过期、固定候选子进程、结果投影和审计已实现。
真实 HTTP/Redis/Worker 黄金风险闭环通过；默认部署启用开关仍关闭，未切换 a6 依赖或迁移实际数据库。
S06 已补进程树、目录、CPU/内存等强制边界；S05 时点证据不代表生产发布准入。

OS-P01-S04 已完成[宿主执行规格](wealth-os-execution-specification.md)：`risk.calculate` 可认证登记和本人查询，
固定输入/候选环境、ProgramRun/attempt、数据库并发幂等、状态 CAS 与同事务审计已实现。
SQLite 与独立 PostgreSQL 的权限、并发、事务和迁移测试通过。S04 时点仅登记未派发，S05 已建立候选 Worker 闭环；
迁移未应用到实际开发/生产库，依赖未切换。该历史开工卡已由 S05—S10 的后续验收承接。

OS-P01-S03 已完成[风险调用适配](wealth-quant-gateway-contract.md)：唯一 Gateway 延迟加载量化接口，
候选风险调用要求固定 S02 环境身份；值、参数和错误映射已在 macOS/Linux arm64 与直接调用对比通过。
其余 26 个公共方法在候选中明确阻断；纯计算不创建 Workspace 或持久结果，旧 I/O 上下文成功/失败均关闭。
现行 a6 依赖和 Worker 派发保持不变，不接受固定候选身份的请求回退到旧版执行。

OS-P01-S02 已完成[隔离候选环境装配](wealth-quant-execution-environment.md)：CPython 3.12.11、
候选 wheel 和两个核心依赖均锁定版本/hash；macOS arm64 离线重建与 Linux arm64 固定镜像的同一风险样本通过。
环境身份、操作白名单、依赖完整性与目录就绪检查已实现，错误版本/缺依赖等真实负例被阻断。
S01 的 filelock 环境缺口已在独立环境补齐；现有 API 环境保持旧版。S02 时点未接入新版 Gateway/Worker，
正式发布准入保持关闭；Linux amd64 仅锁定输入，未实际验收。

OS-P01-S01 已完成[消费盘点](wealth-quant-consumption-inventory.md)：26 个公共端口方法、1 个 adapter
兼容守卫、41 处命名调用与 4 条 Worker 派发均登记 owner、去向和阻断轮次。指定候选 wheel 的两资产风险、
非法输入、公共制品幂等写入与重新打开回读已实测通过；尚无风险 Worker 派发，当前环境缺 filelock，
未验收完整候选环境、Gateway 或浏览器。S02 的隔离环境输入已固定；该历史 wheel 结论不替代后续 S10 源码验收，发布证据只约束非开发发布。

既有不可变发布基线仍固定 `wealth-quant==0.1.0a6`，当前开发和测试使用源码锁。相邻 `0.2.0` 源码的 Workspace、领域 API 与旧 Gateway
存在破坏性差异；源码风险运行链已验收，其余领域调用在 P02 及后续对应轮次迁移。
源码可直接用于开发；未提交研究 Portal 不会因此自动成为公共接口或已发布能力。

2026-09-12 已重订[唯一开发计划](wealth-os-development-plan.md)，采用 8 个大阶段和每次 Codex
开发对应一个 `Sxx` 轮次。当前计划将宿主运行时、执行调用和可视化作为核心主线，模型、完整投资业务、
连续模拟和 AI 按需扩展；完整投资业务不作为运行平台首次发布的前置。以下已有功能均按实际固定版本理解，
不能自动算作新计划轮次完成，运行时和领域消费链均须按对应轮次重新验收。

## 总览

| 领域 | 当前状态 | 主要判断 |
| --- | --- | --- |
| 工程运行 | 可验证 | FastAPI、Next.js、PostgreSQL、Redis、Worker、对象存储、Compose、CI 和备份脚本已经建立 |
| 运维身份 | development 已清理 | PostgreSQL/SQLite/CI/备份等平台身份统一为 `wealth_os`；WealthQuant runtime/artifact 技术身份继续保留，staging/production 首次部署前重验 |
| 数据平台 | 有限固定数据链路已验收 | 来源目录、归档准备、DataVersion、Dataset 冻结、公共就绪、质量与血缘通过真实修订样本验收 |
| 量化 | 因子、策略、回测与 Ridge 开发流程已验收 | 受管 ProgramRun 复用唯一 Gateway 与平台 Worker，结果由原生量化制品回读，页面支持比较和授权报告 |
| 投资研究 | 研究证据链已验收 | 本人项目关联外部材料或固定量化制品，可登记正反证据、假设、结论和人工处置的事件候选 |
| 组合管理 | 单 CNY 账户闭环已验收 | 期初、离线账单确认与冲销、固定估值和单份连续账单的区间绩效均可回读 |
| 风险与建议 | 固定结果及人工处置已验收 | 同一 Gateway 消费 WealthQuant 风险和优化结果，平台记录业务阈值、限期例外和两组调整候选 |
| 投资决策 | 正式人工决定已验收 | 接受、拒绝或推迟时冻结证据，支持撤回、取代和历史回链 |
| 复盘 | 决定与外部事实已关联 | 支持确认成交核验、追加复核、执行偏差、可选归因和人工改进行动 |
| Task/ProgramRun | 核心运行控制台、待办与周期补跑已验收 | 本人运行可查状态及原制品，支持取消重试和投影恢复；运行待办能回链原失败及计划。跨业务通用 Task 持久化仍待独立需求 |
| 搜索、通知、AI | 核心运行检索与周期通知可用，AI 关闭 | 运行检索按本人及来源权限投影。AI 候选闭环等待 WealthAgent 发布与结构化能力。[AI 准入复核](wealth-os-ai-candidate-admission.md) |
| 外部自动交易 | 永久排除 | 券商登录、券商写 connector、自动下单和 PaperBroker 不属于产品，现有门禁阻止重新装配 |

## 当前技术结构

```text
apps/api
  WealthOS 内部 domain / application / infrastructure
  FastAPI API 与 Worker
  QuantGateway application port 与唯一 WealthQuant infrastructure adapter
  SQLAlchemy + Alembic
  Celery Worker 与数据/研究执行

apps/web
  Next.js App Router
  React + TypeScript
  TanStack Query
  shadcn/ui + Radix UI + Tailwind CSS

infra/quant-development
  开发依赖独立锁及相邻 WealthQuant editable 装配

apps/api/vendor/wealth_quant-0.1.0a6-py3-none-any.whl
  现有非开发镜像构建的历史制品

infra / compose*.yml / scripts
  PostgreSQL、Redis、S3 兼容存储
  WealthOS Data Worker、Quant Worker、Prometheus、Grafana
  CI、部署和备份恢复入口
```

数据库事实仍有部分历史模型与目标模型并存。不能因为名称相近就直接合表或删表；每轮开发应先确认事实 owner、真实数据和未来用途。

当前开发基线用唯一 `QuantGateway` 消费 WealthQuant 公共 Python API。旧
`wealth_os` 进程内门面、`wealth_quant_data` client 及旧 Python 研究/回测执行链已移出工程。平台继续
保留数据目录、历史研究/回测读取、风险业务语义和治理事实，不得把这些平台职责误删或反向迁入 WQ。详见
[集成架构](../overview/wealth-quant-integration.md)、[兼容矩阵](wealth-quant-compatibility-matrix.md)与
[迁移关闭记录](wealth-quant-migration-plan.md)。

## 已关闭迁移摘要（历史证据）

以下 M6 摘要按各记录完成时点解释。当前发布身份为 WealthQuant `0.1.0a6`，签名 tag
`v0.1.0a6` 已发布；WealthOS 远端分支已建立。当前依赖、数据库身份和运行边界以本文其它章节、
[兼容矩阵](wealth-quant-compatibility-matrix.md)及实际 lock/Compose 为准。

M6.1 已提供生产强制只读盘点 CLI：数据库会话固定 `default_transaction_read_only=on`，对象存储仅
允许 `ListObjectsV2/GetObject`。项目所有者已确认从未部署 production/staging，当前只进行
development；内容寻址决策将状态更新为 `NOT_APPLICABLE_GREENFIELD`，development 数据继续保留，
首次非开发部署前必须恢复真实盘点。详见[M6.1 状态](wealth-quant-m6-1-production-readonly-inventory.md)。

M6.2 已在独立 WealthQuant `0.1.0a1` 补齐 AKShare/Tushare、fsspec/S3、并发 manifest、native
Qlib、稳定 vectorbt、CVXPY、线性因子风险和旧 identity 只读迁移计划的首个生产适配切片，并更新
本工程固定 wheel。当前仍没有 production/staging 目标证据；这些能力尚未切换旧 writer，详见
[M6.2 状态](wealth-quant-m6-2-production-adapters.md)。

M6.3 已扩展唯一 QuantGateway：兼容预检现在区分代码能力和 optional dependency；平台 DTO 已映射
确定性/CVXPY 优化、线性因子风险、vectorbt 白名单筛选和旧 identity 只读迁移计划。外部来源、对象
发布和 native Qlib 长任务仍必须经受控 Worker，不新增同步 HTTP 计算入口，也不解除 production
cutover 门禁。详见[M6.3 状态](wealth-quant-m6-3-quant-gateway.md)。

M6.4 已建立逐能力 `legacy / shadow / wealth_quant` 路由、hash-only 差异证据、样本 assessment 与
fail-closed 门禁，并把组合优化接为首条真实 API/service 双跑链路。`NOT_APPLICABLE_GREENFIELD` 只在
development 且绑定绿地决定时满足不存在的生产门禁；staging/production 会拒绝该状态。详见
[M6.4 状态](wealth-quant-m6-4-shadow-cutover.md)。

M6.5 已完成绿地边界重审和零阻断退役计划：旧公共 Python 表面一组已 retired；其余九组 API/ORM/
业务编排、审计投影、迁移历史、development 数据和对象均按 WealthOS 平台职责 `KEEP`。当前报告为
`COMPLETE`（1 retired、9 retained、0 blocked、0 ready），没有数据库或对象写入。详见
[M6.5 状态](wealth-quant-m6-5-retirement.md)。

M6.6 已在独立 WealthQuant 工程完成 `open_quant` 稳定 facade、安全 CLI 和 public/v1 API diff 门禁；
数据、实验、模型、制品、回测、风险和组合均可在不启动 WealthOS 时通过普通 Python 调用。WealthOS
该阶段保持当时的 wheel/API 主版本兼容；平台全能力接线已由 M6.7 完成。详见
[M6.6 状态](wealth-quant-m6-6-stable-public-api.md)。

M6.7 已将平台 wheel 精确升级到 `0.1.0a3`，QuantGateway 现覆盖数据、Experiment/Run、模型、
Artifact、Qlib、回测、风险和组合；Snapshot 构建、模型训练、Qlib workflow 和事件回测统一进入
`wealth_os.quant.execute` Worker，并复用 JobRun 的幂等、取消、超时和 stale recovery。API 与 Worker
共享显式 runtime 持久卷，WQ 错误被映射为平台稳定错误码；该阶段建立的可切换基础设施已由 M6.8
在 development 启用。详见[M6.7 状态](wealth-quant-m6-7-gateway-worker.md)。

M6.8 已在 development-only 绿地边界内将可迁移量化核心切到 WealthQuant 权威：新增统一 `/quant`
数据、实验、制品、风险、vectorbt 与原生任务入口，组合优化服从同一决定，旧事件回测与旧 Qlib 创建
入口失败关闭但历史结果继续可读。决定、精确能力和回滚绑定内容哈希；staging/production 明确禁用。
详见[M6.8 状态](wealth-quant-m6-8-development-authority.md)。

M6.9 已将技术事实和平台事实冻结到随 wheel 发布的机器契约，删除旧同步事件回测和平台内 Qlib
执行链、专用镜像与前端旧入口；当前消费 WealthQuant `0.1.0a6` 独立 release manifest。WealthOS
policy 会验证唯一 wheel、内容 hash、精确 lock、禁止反向依赖和旧实现不可恢复。详见
[M6.9 状态](wealth-quant-m6-9-ownership-cleanup-release.md)。

M6.11 已进一步删除 WealthOS 旧 Python runner、参数/vectorbt 扫描、walk-forward 验收、旧 Research
Celery task、Sandbox Gateway 和四个创建 API；历史运行、制品、回测与人工治理继续只读保留。新量化
计算只通过 WealthQuant 公共接口，本地策略直接导入 WealthQuant。详见
[M6.11 状态](wealth-quant-m6-11-python-research-backtest-retirement.md)。

M6.12 已完成 development 的 L1—L4 数据事实切换：标准数据页只读 WealthQuant Snapshot/分区，旧
`/data/standard-items/{code}/read|partitions` 与 Data Worker 技术 writer 已关闭，来源健康、目录、权限
和实时不落库查询继续由 WealthOS 负责。历史表/对象没有删除。详见
[M6.12 状态](wealth-quant-m6-12-l1-l4-data-fact-cutover.md)。

M6.13 已关闭 WealthOS 剩余量化 ORM 技术 writer：RiskSnapshot、PortfolioOptimizationRun、
FactorModelRelease、RunArtifact 和旧 Python Strategy/Signal 不再产生新技术事实；历史查询、研究复核、
既有候选采用/驳回及策略暂停/退役保留。QuantGateway 已补齐原生优化与 Model Registry 事件链。详见
[M6.13 状态](wealth-quant-m6-13-risk-model-artifact-orm-closure.md)。

M6.15 已完成迁移关闭审计，状态为 `CLOSED_DEVELOPMENT_SCOPE`。15 项控制确认 WealthQuant 独立运行、
单向依赖、不可变发布消费、唯一 Gateway/Worker、L1—L4 与全部量化技术事实归属、旧 writer 关闭及
历史数据保护；development 没有未处置 blocker。项目从未部署 staging/production。WealthQuant a6
签名提交已 fast-forward 到远端 `main`，远端 workflow 已移除 PyPI environment、OIDC 写权限和发布命令；
该记录完成时尚未创建 a6 tag 或推送 WealthOS，随后已完成签名 `v0.1.0a6` tag 与 WealthOS 分支发布。
release workflow 仍只构建验证制品，不向 PyPI 发布。详见
[M6.15 关闭审计](wealth-quant-m6-15-migration-closure-audit.md)。

M6.16 已完成前端消费面纠偏：标的详情、再平衡和研究 client 不再调用已删除的 Strategy、Signal、
Backtest、FactorModelRelease 与 PortfolioOptimization API；旧组件和类型已物理删除。新增的 OpenAPI
路径门禁会在全局 policy 中阻断不存在或已退役的前端 API。详见
[M6.16 前端消费面收口](wealth-quant-m6-16-frontend-consumer-closure.md)。

M6.17 已完成单一量化权威收口：WealthQuant 是唯一量化技术事实与计算 owner；WealthOS 删除
legacy/shadow 路由和组合优化后端选择，只能通过唯一 QuantGateway/Quant Worker 消费公共 API。
非开发准入证据继续失败关闭，但不能选择或恢复平台量化后端。详见
[M6.17 单一量化权威](wealth-quant-m6-17-single-authority.md)。

M6.18A 已完成 12 个旧 ORM 消费者拆除：外围量化数据读取不再接触旧 DataAsset、Snapshot、Release、
QualityIssue、SourceSelectionPolicy 或 consumer query port；QuantGateway 新增契约注册表驱动的
canonical catalog + 有界分区读取。底层旧 ORM、repository、migration 与表已在 M6.18C 物理删除。
详见[M6.18A 记录](wealth-quant-m6-18a-old-orm-consumers.md)。

M6.18B 已把外部来源配置、凭证引用、启停、健康投影和审计迁入普通平台库的独立控制面表；FastAPI
来源路由和 Data Worker 不再装配旧 Connector registry、SourceStream 探针或 DataPlatform UOW，
连接测试只经 QuantGateway 调用 WealthQuant 来源 adapter。详见
[M6.18B 记录](wealth-quant-m6-18b-source-control-plane.md)。

M6.18C 已物理删除旧 `domain|application|infrastructure/data`、consumer/runtime、cutover 工具、
专属测试与 30 个 `wealth_data` migration；Alembic 收敛到平台 `Base.metadata` 和四个必要迁移节点。
3 个没有 WealthQuant Snapshot/有界读取契约的旧 live 项已退役，禁止恢复平台 provider proxy。
至此 M6.18A/B/C/D 全部完成。详见
[M6.18C 记录](wealth-quant-m6-18c-legacy-data-retirement.md)。

M6.19 已完成 development 数据库归零：Docker Desktop 正常恢复后，正式入口精确校验 Compose
project/service 标签和数据库 identifier，仅 drop/create `wealth_quant` 并迁移到 `20260819_0126`
head，没有删除 PostgreSQL、Redis、WealthQuant runtime 或制品 volume。运行验收确认 51 个已退役旧表
和 5 个旧 lineage 列均不存在，129 个当前表中除 `alembic_version` 外的业务表全部为空；实际证据见
[M6.19 记录](wealth-quant-m6-19-development-database-reset.md)。该动作发生在 M6.18C 之前，数据库归零
与源码/迁移物理退役分别保留独立证据。

M6.20 已完成数据库结构清理：新增 `20260820_0127`，删除 12 个失效或冗余索引/约束，补齐
10 个当前 ORM 索引。development PostgreSQL 从空库完整重放到 0127 后 `alembic check` 为零漂移，
已清除对象残留为 `0`、所需索引为 `10`、精确重复索引组为 `0`，旧量化表/schema 保持为 `0`。
0127 migration 不删除业务表或业务行；最终绿地验证按批准范围归零了 development 数据库，但未删除
volume，也未触碰 test/staging/production。服务已恢复健康；详见
[M6.20 记录](wealth-os-m6-20-database-structure-cleanup.md)。

M6.21 已修复前端 OpenAPI 契约门禁的三类漏检：路径族前缀不再冒充已发布 endpoint，模板字符串会
解析完整动态参数及其后缀，GET/POST/PUT/PATCH/DELETE 必须与 OpenAPI operation 一致。Data Platform
客户端已收敛为完整 `/api/v1/*` 路径；错误后缀、错误方法、动态不可审计路径和仅前缀命中四类负向
样本均进入 required policy。运行时 OpenAPI manifest、生成 TypeScript schema 和前端实际调用现已
形成闭环；详见 [M6.21 记录](wealth-os-m6-21-contract-gates.md)。

M6.22 已完成 development 发布准入固化：所有架构与 production 显式安装 WealthQuant
`optimization` extra，Qlib 继续只在 AMD64 安装；已无执行对象的旧 Data Platform S3 job/skip 同步
退役，核心 API 要求零 pytest skip。ARM64 完整容器门禁、不可变 PostgreSQL 备份与双目标恢复、
0127 catalog 零漂移、全栈健康和 Chrome 登录→标准数据→WealthQuant Snapshot 空状态路径均已通过。
该记录不代表 staging/production 已部署；详见
[M6.22 记录](wealth-os-m6-22-delivery-freeze.md)。

## 当前 Web 入口

认证后当前存在的主要页面：

- 工作台：`/home`。
- 数据：`/data/sources`（外部数据源）与 `/data/assets`（标准数据）；其它旧数据页面已删除。
- 研究：`/research/projects`、materials、evidence、hypotheses、events、watchlists、instruments；证券详情位于 `/research/instruments/[marketCode]/[symbol]`。
- 量化：`/quant/factors`、`/quant/strategies`、`/quant/experiments`、`/quant/models`、`/quant/projects` 和 `/quant/artifacts`；项目创建入口为 `/quant/projects/new`。
- 组合：`/portfolio/accounts`、positions、targets、performance。
- 风险：`/risk/issues`、alerts、exposures、exceptions。
- 决策：`/decisions/proposals`、records、external-facts、reconciliation。
- 复盘：`/reviews/decisions`、periodic、attribution、actions。
- 任务：`/tasks/attention`、runs、notifications、search。
- 设置：`/settings/onboarding`、security、connections、preferences、backups、activity、system。

主导航使用工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理和设置十个入口；除工作台外，一级入口只展开或收起二级菜单，具体工作区页面可直接访问。

已经退役的 `/dashboard`、`/workflows`、`/learning`、`/orders`、`/brokers`、`/performance`、`/markets`、`/news`、`/watchlists`、`/strategies`、`/backtests`、`/system`、`/settings/sessions` 和旧交易执行路径不提供兼容跳转。

## 数据能力

当前标准数据目录包含 27 项 WealthQuant Snapshot 产品投影，覆盖证券身份、交易日历、日 K、停复牌、复权因子、公司行动、财务、指数、基金、宏观与利率等量化输入。原 3 项 live 契约已在 M6.18C 退役；平台不再提供通用 DataAsset 目录或第二套 L1—L4 分区物化链路。

当前 WealthOS 保留的平台数据能力：

- 独立来源控制面：WealthQuant capability 投影、凭证引用、启停、健康观察与配置审计。
- 27 项标准产品目录投影，以及通过 QuantGateway 进行的 Snapshot catalog、manifest 分区和有界读取。
- 数据/研究 Job 的平台编排、幂等、取消、超时、恢复、审计和用户可见状态。
- WealthQuant runtime 与 artifact reference 的持久化挂载、健康检查和结构化错误映射。
- 平台权限、secret 最小注入、来源配置审计和业务对象对量化制品的稳定引用。

DataContract、Parquet、manifest、质量、lineage、PIT、DatasetSnapshot 和 QueryReceipt 的核心实现与
技术事实均归 WealthQuant；它们不再由 WealthOS ORM、旧 Data Worker 或平台第三方来源包直接实现。

OS-P02 已验证有限归档的公共读写、固定 Dataset 和输入血缘。直接 Python 与平台 Worker 在固定样本上对齐身份与数值；真实修订先后版本分别保持授权并可精确重放。样本覆盖已授权的历史范围。在线供应商采集和全市场 PIT 生产物化仍待独立范围与目标环境验收。[数据阶段验收](wealth-os-p02-acceptance.md)

## 量化与研究能力

开发环境的量化主线如下。

- 因子目录和固定评估支持数值、覆盖、IC、分组收益、比较与授权报告。[因子工作台验收](wealth-os-factor-workbench-acceptance.md)
- 受管策略版本与固定申请可直接由平台 Worker 执行，保存原生结果，并以固定行情执行回测、比较与人工复核。[策略平台验收](wealth-os-strategy-mvp-acceptance.md)
- Ridge 基线、固定预测、模型比较及人工采用回滚复用同一执行链。正式锁定测试与完整可靠度需独立研究证据。[模型收尾](wealth-os-model-closeout.md)

历史制品和已有技术能力包括：

- Strategy、StrategyVersion、StrategyRun 和 Signal 历史只读/治理投影；不再是新技术事实 writer。
- BacktestRun、净值点、成交和报告历史投影；新回测结果只归 WealthQuant。
- WealthQuant 原生事件回测、vectorbt 结构化初筛、walk-forward 验证与前视审计。
- WealthQuant 原生 Qlib 工作流、模型与安全制品；WealthOS 保留历史 ResearchRun、RunArtifact 和 FactorModelRelease 投影。
- 历史研究人工 review、既有策略暂停/退役和历史健康检查读取；旧晋级与健康重算已关闭。
- 数据治理快照（DatasetSnapshot）/Release、代码、参数、环境和结果 hash 证据。

旧研究页面中的内部恢复链接已经改到正式量化模块，后续按已确定的中低频目标链路把仍有价值的能力接入 `/quant/projects` 等具体工作区。

历史 a6 制品曾用于验收固定 L4 上的 Experiment/Run、安全制品、Ridge、Validation、模型登记和 Qlib 受控端口。WealthOS ResearchRun/RunArtifact 保留历史读取与业务治理，旧 writer 继续失败关闭。

旧计划下的首个纵向切片已经形成：WealthQuant `0.1.0a6` 可从固定 L2 STANDARD 历史执行 PIT，生成
UniverseSnapshot、简单动量 FeatureSnapshot 和 inference DatasetSnapshot，再生成研究信号并在下一
交易日进入事件回测。WealthOS 只通过 QuantGateway 映射这一公共能力；直连与 Gateway 的三个 manifest、
信号、回测和 workflow hash 已由同一黄金样本证明一致，重复运行复用 manifest，同日执行失败关闭。

P07 已接入本人项目、材料与固定结果、证据、假设和结论。研究判断由用户登记并复核，正式决定引用已核对的研究和量化证据。[阶段收尾](wealth-os-p07-closeout.md)

## 组合、风险、决定与复盘

当前已有：

- Portfolio、Account、Position、Lot、CashMovement 和 ledger snapshot。
- 离线 broker statement 导入、公司行动事实、外部已发生事实和 reconciliation。
- 多币种估值、TWR、XIRR、Brinson、因子归因、基准和回撤。
- InvestmentPolicy、RiskBudget、RiskSnapshot、风险规则和检查结果。
- PortfolioOptimizationRun、RebalanceProposal 和调整前后分析。
- 日度、交易和月度 Review 页面与服务。

这些能力中仍有历史 order/trading 命名和模型。未来是否保留，以“是否服务手工投资管理、历史事实和确定性分析”为准；任何券商写入或自动交易能力都不恢复。

## 任务与运行

ProgramRun 保存数据准备、固定因子、策略、回测和风险等已接入动作的运行状态、尝试及制品引用。`/tasks/runs` 提供授权的运行详情、结果与恢复。固定策略计划和人工补跑走同一宿主队列；`/tasks/attention`、`/tasks/notifications` 和 `/tasks/search` 分别展示本人运行待办、周期通知和授权检索。[周期运行收尾](wealth-os-p06-closeout.md) · [待办与检索验收](wealth-os-run-tasks.md)

Task 领域保留独立状态定义。跨业务 Task 持久化、业务事实生成 Task 和全域活动投影需按新增范围独立验收。

## 当前主要缺口

- 核心发布仍需 WealthQuant G01、宿主不可变运行时及目标环境复验。已核对内部包完整性，本机源码演练覆盖升级和恢复。[P08 收尾](wealth-os-p08-closeout.md)
- 连续模拟等待 SIM-G01 支持父账户状态承接后续固定信号及会话。AI 候选等待 WealthAgent 独立服务与结构化解释契约。[连续模拟准入](wealth-os-continuous-simulation.md) · [AI 准入](wealth-os-ai-candidate-admission.md)
- 模型验收覆盖固定 Ridge 开发样本；投资扩展覆盖代表性单 CNY 账户。完整模型可靠度、跨币种、任意多账单区间和改进行动调度需独立样本及范围。[模型收尾](wealth-os-model-closeout.md) · [投资收尾](wealth-os-p07-closeout.md)

以后启动发布或按需扩展时，按[交接条件](wealth-os-development-plan.md#14-收尾交接与复验顺序)重新核验。

## 维护接手

从仓库根目录执行：

```bash
git status --short --branch
git log --oneline --decorate -8
./scripts/wealth-os development config
```

然后阅读：

1. [产品边界](../overview/product-boundaries.md)
2. [系统架构](../overview/system-architecture.md)
3. [WealthQuant 集成架构](../overview/wealth-quant-integration.md)
4. 本文
5. [开发计划](wealth-os-development-plan.md)
6. [测试指南](../development/testing.md)
7. 涉及前端时完整阅读[前端 UI 开发规范](../development/frontend-ui.md)

只有在处理首次非开发部署、回滚或迁移审计时，才额外阅读[迁移关闭记录](wealth-quant-migration-plan.md)和对应 M6 证据。

代码、迁移、测试、运维和用户流程一致后，能力才能标记为可用。历史测试数字和旧计划结论不能替代当前工作树验证。
