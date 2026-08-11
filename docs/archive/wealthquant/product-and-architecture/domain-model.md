# 领域模型

类型：稳定设计
状态：维护中
最后核验：2026-07-23
权威范围：目标领域划分、核心对象、状态机、对象关系与业务不变量

> 本文描述目标模型。对象是否已经实现、字段是否已迁移，以代码、迁移和[当前状态](../../../project/status.md)为准。

## 领域地图

| 领域 | 核心对象 | 主要职责 |
| --- | --- | --- |
| 身份与审计 | `User`、`Role`、`LoginSession`、`AuditLog` | 身份、权限、会话和受保护动作 |
| 市场与证券 | `Market`、`Exchange`、`Instrument`、`TradingCalendar`、`MarketRule`、`CorporateAction` | 可交易对象、日历、规则和公司行动 |
| 数据治理 | `DataProductSpec`、`DataProvider`、`SourcePolicyVersion`、`PipelineRun`、`RawObject`、`CanonicalPartition`、`DatasetSnapshot`、`DatasetRelease`、`QualityCheckResult`、`DataQualityIssue`、`DataLineageEvent` | 数据契约、来源、时间点正确性、发布、质量和复现 |
| 研究实验 | `ResearchExperiment`、`ResearchRun`、`RunArtifact`、`ParameterStudy`、`WalkForwardStudy` | 研究版本、运行、制品和验证 |
| 策略 | `Strategy`、`StrategyVersion`、`Signal`、`Forecast` | 策略定义、版本化逻辑和可解释输出 |
| 投资政策 | `InvestmentPolicy`、`RiskBudget`、`ApprovalPolicy` | 组合目标、限制、风险预算和审批规则 |
| 组合决策 | `Portfolio`、`Account`、`Position`、`PositionLot`、`TargetPortfolio`、`TargetPosition`、`RebalanceProposal`、`RebalanceLeg` | 从当前持仓到目标组合的转换与成本归属 |
| 风险 | `RiskCheck`、`RiskFinding`、`StressScenario`、`ExposureSnapshot` | 组合、调仓和订单的风险判定 |
| 订单与券商 | `OrderPlan`、`Order`、`Trade`、`BrokerAccountSnapshot`、`BrokerOrderEvent`、`ReconciliationIssue` | 审批、执行、外部状态和对账 |
| 绩效与复盘 | `PerformanceDaily`、`AttributionResult`、`StrategyHealth`、`TradeReview`、`PeriodicReview` | 绩效、归因、纪律和反馈 |
| 任务治理 | `JobDefinition`、`JobRun`、`JobStep` | 异步任务、租约、进度、重试和恢复 |

## 总体决策链

```mermaid
flowchart LR
    Dataset["DatasetSnapshot"] --> Run["ResearchRun"]
    Version["StrategyVersion"] --> Run
    Run --> Signal["Signal / Forecast"]
    Signal --> Target["TargetPortfolio"]
    Policy["InvestmentPolicy"] --> Target
    Budget["RiskBudget"] --> Target
    Current["Account / Position"] --> Proposal["RebalanceProposal"]
    Target --> Proposal
    Proposal --> Risk["RiskCheck"]
    Risk --> Plan["OrderPlan"]
    Plan --> Order["Order"]
    Order --> Trade["Trade"]
    Trade --> Reconcile["ReconciliationIssue / resolved"]
    Trade --> Performance["Performance / Attribution"]
    Performance --> Review["PeriodicReview"]
    Review --> Version
```

任何阶段都不能仅凭名称或页面状态代替上游对象引用。订单必须能够追溯到调仓建议、目标组合、策略版本、数据快照和投资政策。

## 市场与数据

### `Market`

代表交易制度与估值时区边界。`code` 是应用内稳定市场代码，`country_code`
使用 ISO 3166-1 alpha-2，并作为跨市场因子模型的正式国家分类证据。市场导入
可以对 `CN`、`CN_A`、`HK`、`US` 使用受控映射，其他市场必须显式提供国家；
系统不从证券名称、币种或交易所简称猜测国家。

### `Instrument`

代表一个可识别的证券或交易工具。代码、名称和上市状态可以变化，但内部 `instrument_id` 保持稳定。市场代码、供应商代码和券商代码通过映射维护，不作为主键。

### `MarketRule`

按市场、品种和有效时间保存 tick、最小交易单位、涨跌幅、结算、卖空、费用和交易时段规则。回测和执行按交易日期加载相同规则接口。

### `Instrument`、`InstrumentIdentifier` 与 `CorporateAction`

- `Instrument.id` 是永久内部标识，不随 ticker、交易所简称或 provider symbol 变化。
- `Instrument.symbol` 只表示当前主交易代码；历史代码和外部标识保存在 `InstrumentIdentifier`。
- identifier 必须记录 `valid_from` / `valid_to`、`known_at`、`ingested_at` 和 provider；历史查询先按有效期定位，再按已知时点限制。
- `CorporateAction` 以 provider、source event 和 source hash 形成不可变版本；同一事件修订时追加，不覆盖旧公告。
- 公司行动至少区分 ex date、record date、payable date、effective_at、known_at 与 ingested_at；回测只能使用决策时点已知版本。
- `CorporateActionEntitlement` 以公司行动版本和账户唯一，冻结登记日持仓/批次快照、现金、税额、有符号证券数量变化、执行模式和输入哈希；已结算公告发生修订时进入人工核对，不自动二次入账。
- `terminal_cash_settlement` 只接受显式确认的权威文件条款；其实际事件把登记日全量股份变为零，并为每个 FIFO 批次冻结释放成本、现金处置价款和批次实现盈亏。证券主数据退市本身不能生成该事件。
- `CorporateActionLedgerEvent` 把应收、现金派付和证券交付分开；事件类型幂等，实际晚到处理日与计划派付日分别保存。`CorporateActionLotAllocation` 保持正向送转或整股并股前后的 FIFO 批次总成本基础守恒。
- 原始成交价格与公司行动账本配套使用；`qfq/hfq` 是研究价格转换，不得再次派息或改变持仓。
- `DailyBarRecord`、`AdjustmentFactorRecord` 和 `FinanceBasicRecord` 通过交易日或报告期解析当时有效 identifier 并保存 `instrument_id`；来源 ticker 继续保留用于审计，不承担永久身份职责。
- `AdjustmentFactorRecord` 按 provider、交易日和 `source_hash` 追加修订，并记录 `known_at` / `ingested_at`；消费者必须按知识截止时间选择版本，不得用最新因子覆盖历史回测。
- `OrderPlan` 在创建时解析当前有效证券，`Order` 和 `Trade` 继承同一 `instrument_id`；market/symbol 只保存提交到外部执行边界时使用的代码证据。
- `Position` 以 `account_id + instrument_id` 唯一，ticker 变化只刷新当前展示代码，不拆分经济上属于同一证券的持仓。

不变量：ticker 是可变标识，不能作为跨行情、研究、组合和交易的永久外键。兼容期允许业务表保留 symbol，但新增身份关联必须面向 instrument_id。

### `DatasetSnapshot`

不是简单复制全部数据，而是可解析的冻结清单。数据治理对象、字段要求、发布状态和完整不变量以[数据模块架构与用例](../../../overview/data-module-architecture.md)为权威来源；本文保留它与投资领域的关系。

快照至少包含：

- 数据项与分区；
- 时间范围和 as-of 时间；
- provider 与 raw snapshot 引用；
- schema、转换和质量规则版本；
- 文件 hash；
- 已知质量问题；
- 创建时间和创建原因。

不变量：相同 `DatasetSnapshot` 的内容不可原地修改；修复数据必须生成新快照。

`DatasetRelease` 通过 `current`、`research`、`production` 等受控别名指向不可变快照。别名切换必须使用乐观并发并写审计，不能修改快照内容；阻断快照不能进入 `production`。

`PipelineRun` 表达数据领域运行及其产出，`JobRun` 表达 Worker 执行、租约、进度、取消和重试。两者必须显式关联和映射状态，不得让执行状态替代数据发布事实。

### 时间语义

需要区分：

- `effective_at`：事实对业务生效的时间，例如财报所属期。
- `known_at`：系统或市场在何时能够知道该事实，例如公告发布时间。
- `ingested_at`：系统实际采集时间。

`DataItemRecord` 是通用数据项的不可变来源版本：

- 业务主键由 `data_item_code + provider_code + key_hash` 标识；
- 来源版本由 `source_hash` 标识，同一来源版本重复入库保持幂等；
- 同一业务主键发生上游修订时追加新版本，不覆盖旧值；
- point-in-time 查询必须同时满足 `effective_at <= decision_at` 和 `known_at <= decision_at`，再选择该时点最新的 `known_at / ingested_at` 版本；
- `observed_at` 仅为兼容字段，新代码不得把它当作 `known_at`。

研究的 point-in-time 查询使用 `known_at`，不能只按 `effective_at` 回填。冻结快照同时保留物理版本数与折叠后的逻辑记录数，才能解释为什么某次历史运行选择了特定修订。

## 研究与策略

### `ResearchExperiment`

表示一个持续研究问题，例如“中证 800 质量价值月度轮动”。它组织多次运行，但不等同于单次回测或某个策略版本。

### `ResearchRun`

统一承载因子分析、快速回测、事件回测、参数扫描和 walk-forward 子运行。至少记录：

- `experiment_id`；
- `strategy_version_id`；
- `dataset_snapshot_id`；
- `code_hash` 与 Git commit；
- `environment_hash`；
- 参数和随机种子；
- 市场规则、费用和滑点版本；
- 研究引擎执行语义版本，包括数据可见时点、信号时点和成交时点；
- 状态、进度、日志和制品引用；
- 数据质量门禁、复核状态、复核版本、说明、时间和复核人；
- 开始、结束、取消和失败信息。

### `RunArtifact`

保存冻结数据快照、快照 manifest、执行日志、权益曲线、交易明细、指标、参数热力图、HTML 报告或模型文件的元数据与对象存储引用。大制品不直接写入 PostgreSQL。

当前实现按 `research_run_id + kind` 唯一，保存 `storage_backend`、bucket、object key、媒体类型、压缩编码、大小、行数和 SHA-256。对象 key 由用户、任务和制品类型确定；数据库重试不得产生新路径或覆盖不同内容。`dataset_snapshot` 的 canonical hash 必须与 `ResearchRun.dataset_snapshot_hash` 一致，`dataset_manifest` 汇总覆盖与复现哈希，`execution_log` 保存受限策略输出。

### `StrategyVersion`

策略发布的不可变版本。除源码和参数 schema 外，还要声明：

- 支持市场和频率；
- 所需数据项；
- universe 规则；
- 信号与组合构建入口；
- 调度；
- 默认成本模型；
- 验证状态；
- 停用条件。

当前 `StrategyVersion` 还保存可变的生命周期与最新健康摘要，用于快速准入判断；历史事实由两类追加模型承载。`StrategyHealthScanRun` 以政策与计划日期唯一，记录扫描数量、健康/关注/阻断和自动暂停汇总；`StrategyHealthCheck` 以批次与策略版本唯一，冻结触发来源、原始 findings、检查前后生命周期、自动动作和时间。定时阻断可以从 `active` 自动转为 `paused`，但任何恢复都必须由用户在最新检查通过后显式执行，避免系统把修复中的策略静默重新上线。

### 标准策略输出

策略不直接输出券商订单。推荐接口分为：

```text
Universe
  -> Features
  -> Signals / Forecasts
  -> TargetPortfolio
```

快速研究与事件验收可以使用不同执行器，但必须映射到相同结果 schema。

## 投资政策与组合决策

### `InvestmentPolicy`

代表用户对某个组合的长期管理约束，必须版本化。至少覆盖：

- 允许的市场、资产、账户和策略；
- 基准、目标波动和现金范围；
- 单票、行业、市场、币种和因子限制；
- 最大回撤与风险预算；
- 单日和单周期换手；
- 流动性与退出天数；
- 订单金额、价格偏离和审批规则；
- 策略暂停、组合降风险和紧急停止规则。

当前实现已版本化允许市场、现金上下限、单一证券上限、单次换手上限、最小调仓权重，以及按市场配置的佣金、最低佣金、买卖税费和保守滑点。政策还可冻结一个绩效基准的永久证券身份和市场/代码快照；基准必须属于允许市场。目标组合保存时绑定政策版本，后续政策变更不会改写旧目标证据；行业与币种限制由独立 `RiskBudget` 承载，因子和审批规则按路线图继续扩展。

### `RiskBudget`

表示组合在明确压力情景下愿意承担的损失边界，独立于投资政策版本化。当前实现为每个允许市场维护一个负向冲击，计算：

```text
单票压力贡献 = 目标权重 × abs(市场冲击)
组合压力损失 = Σ 单票压力贡献
```

目标保存时必须同时满足组合压力损失上限和最大单票压力贡献上限，并冻结活动预算版本。预算还可启用协方差、流动性以及行业/币种暴露硬门禁：年化波动率、单日 VaR/权益、HHI、日成交量参与率、最大持仓退出天数、单一行业权重和单一币种权重均是版本字段。预算更新会把旧目标标记为 `risk_outdated`，相关未转换建议标记为 `superseded`；批准和转单阶段再次确认预算、风险快照、账户现金和持仓仍一致。

`InstrumentClassification` 是证券行业分类的 point-in-time 事实，保存分类体系、层级、代码/名称、provider、内容哈希、有效期、`known_at` 和 `ingested_at`。当前 A 股 `cn_a_instruments` 同步会追加 `TUSHARE_INDUSTRY` 一级记录，同内容重放幂等复用，分类变化追加新记录，不覆盖旧决策证据。目标保存时按 `as_of` 和知识截止选择记录；`TargetPosition` 冻结币种、行业、分类体系和具体记录 ID。启用暴露门禁后，分类缺失、单一行业超限或含现金的单一币种权重超限均直接拒绝。现金目标在目标层按组合本位币计入币种暴露；跨币种执行仍受换汇和结算能力边界约束。

### `TargetPortfolio`

某个策略或组合决策在指定 `as_of` 时刻希望达到的持仓状态。包含 `TargetPosition`、现金目标、生成原因和输入证据。

`TargetPortfolio` 可以来自单策略，也可以由多策略分配器合并。合并过程必须保留每个策略的贡献和冲突处理结果。

当前多策略实现采用资金袖套（strategy sleeve）模型：现金目标与所有袖套资金权重合计为 1，每个袖套内部证券权重独立归一为 1，最终证券目标权重为 `sleeve_weight × instrument_weight` 按永久证券身份求和。这样策略只负责自己资金范围内的目标，不直接争抢订单或修改其它策略。

`TargetStrategyContribution` 对每个目标持仓保存 `strategy_id`、`strategy_version_id`、可选 `strategy_run_id`、策略代码/版本快照、袖套资金权重、袖套内证券权重和最终贡献权重。相同证券被多个策略选中时合并为一个 `TargetPosition`，但每条贡献仍独立保存；`input_snapshot.strategy_composition` 同时冻结所有袖套和 overlap 摘要。合并后的集中度、市场范围和压力损失统一经过组合政策与风险预算门禁，不能通过拆成多个袖套绕过单票上限。

### `RebalanceProposal`

把所选账户集合和目标组合转换成可执行建议。转换时处理：

- 当前持仓、现金和未完成订单；
- 最小交易单位、碎股和价格精度；
- 费用、税费和滑点；
- 涨跌停、停牌、T+1 和可卖数量；
- 最小调仓阈值和换手上限；
- 多账户资金分配；
- 流动性和退出天数。

`RebalanceProposal.account_ids` 冻结参与计算的账户集合，兼容字段 `account_id` 保存主账户。组合层只计算一次聚合持仓到目标持仓的差额，避免每个账户独立追目标造成重复换手；账户层先按可卖数量拆分卖出，再优先已有持仓并按可用现金拆分买入。每个 `RebalanceLeg.account_id` 必须说明真实执行账户，并同时保存当前权重、目标权重、差异、建议数量、预计成本、分配原因、阻断和人工覆盖。

状态建议：

```text
draft -> calculated -> risk_checked -> awaiting_approval
   -> approved -> converted_to_order_plan
   -> rejected / expired / superseded
```

新的目标组合产生后，旧建议不得静默复用；应标记 `superseded` 或重新计算。

当前首条可用实现以不可变目标版本、输入快照哈希和建议 `generation` 保证基本一致性：有效期内相同输入返回同一建议；过期后原建议进入 `expired`，相同账户状态可生成下一代建议。政策更新会把旧目标标记为 `policy_outdated`，风险预算更新会把旧目标标记为 `risk_outdated`，同名目标更新会把旧目标标记为 `superseded`；三者关联的未转换建议均进入 `superseded`。批准与拒绝均使用 `review_version` 乐观并发控制；拒绝必须记录原因和时间，且已拒绝建议不能再批准或转单。批准和转单时还会重验目标、政策与风险预算状态。

批准前允许对可执行腿做“只减不增”的人工覆盖。`recommended_quantity`、`recommendation_status` 和 `recommendation_reason` 永久保存算法原始输出，`suggested_quantity` 表示当前待审批数量；人工数量只能为 0、算法原始数量，或不超过原始数量的整手数量。每次调整新增不可变 `RebalanceAdjustment`，记录版本、原因、操作者和逐腿前后值，并递增同一 `review_version`。服务端使用建议生成时冻结的成本参数重算逐腿费用、滑点、净现金影响和汇总换手，重新执行现金容量门禁；数量 0 表示本轮跳过，不删除算法证据。恢复原始数量同样形成一个新调整版本，不能删除历史。

批量审批不是共享一个“全部同意”标记。请求中的每条建议都必须提供独立 `proposal_id`、`expected_review_version` 和可选说明，`review` 建议仍必须逐条填写说明。服务端按固定 ID 顺序锁定全部建议并在同一数据库事务内调用单条审批门禁；任一建议无权访问、过期、失效、阻断或版本冲突时整批回滚，不能留下部分批准。每条成功建议继续产生独立批准审计，便于后续逐建议追责。

submitted 订单在执行系统接受时原子预占现金或可卖数量。再平衡把预占状态为 `active` 的订单数量计入预计持仓，并把订单、计划、现金预占和数量预占冻结进输入快照；draft、`risk_checked`、`approved` 或迁移前没有可靠预占的活动对象仍保守阻断。转单前完整比较订单状态快照，任何成交、撤单、新计划或预占变化都要求重算。

预占不改变账面 `cash_balance` 或持仓 `quantity`，只改变 `available_cash` / `available_quantity`。买单预占使用订单计划的预计总现金支出，不再只预占参考价乘数量。每笔部分成交只释放并消耗本次对应的现金或可卖数量，`filled_quantity` 累计成交、`remaining_quantity` 表示未成交数量、`average_fill_price` 保存成交量加权均价；剩余预占继续保持活动，最后一笔成交后才全部释放。部分成交后撤单只释放剩余资源，已经成交的现金流水和持仓事实不回滚。该顺序避免活动订单重复占用资源，也避免成交时二次扣减。

`transaction-cost-v2` 按 `market` 从政策快照选择参数。滑点先按不利方向形成预计成交价；券商佣金可组合成交额基点、每股费率、最低/最高费用和取整单位；监管组件分别声明买卖方向、成交额/数量基础、费率、上下限和 `half_up` / `ceiling` 取整。建议现金门禁使用卖出净回款和买入总支出，逐腿保存费用组件、滑点与净现金影响。没有 v2 标识的历史快照继续按 `transaction-cost-v1` 合并税率计算。

`RebalanceLeg.estimated_fee_breakdown`、`OrderPlan.estimated_fee_breakdown` 和 `Trade.fee_breakdown` 保存逐项金额、代码、名称、类别和计费基础；计划同时冻结模型版本、完整成本参数、官方来源和核验日期。再平衡转单继承建议快照，手工计划绑定创建时活动政策。simulated 部分成交按订单累计费用重算后分配本笔增量，因此最低费、最高费、向上取整和 FINRA 单笔封顶不会因拆单重复；正式券商成交则保存券商回报的佣金/税费事实。现金流水直接使用净现金影响，滑点已体现在成交价中，不能再次扣减；券商优惠、豁免和账单舍入差异仍必须通过对账确认。

### `PositionLot` 与 `TradeLotAllocation`

`Position` 仍是账户与证券维度的交易容量汇总，不能承担策略所有权和成本核销历史。`PositionLot` 保存每一批剩余持仓的开仓成交、原始/剩余数量、含买入费用的原始/剩余成本基础、单位成本、币种、来源类型以及可选的策略/版本/运行标识。`TradeLotAllocation` 是成交与批次之间的不可变分配事实：买入为 `open`，卖出为 `close`，并保存数量、成本基础、卖出毛收入、费用和实现盈亏。

`OrderPlan.ownership_allocation` 在创建时冻结归属权重。直接策略信号绑定信号对应的策略版本；多策略再平衡按目标持仓的 `TargetStrategyContribution` 相对权重冻结。成交不会重新查询最新策略定义。未被策略证据覆盖的权重保留订单来源，迁移/同步持仓分别使用 `unassigned_import` / `unassigned_position`，不得根据当前目标反向猜测历史归属。

卖出采用版本化 `position-lot-fifo-v1`：按 `opened_at`、创建时间和 ID 稳定排序核销，部分核销按数量比例分配成本、毛收入和费用，最后一项吸收舍入差额以保证数量和现金守恒。汇总 `Position.average_cost` 从所有未平批次的剩余成本重新计算。该模型服务投资绩效与风险解释，不等同于不同国家/券商的税务 lot 选择、洗售规则或官方已实现盈亏；需要报税时必须以券商税务文件为准。

同一订单可以关联多笔 `Trade`。simulated 路径以订单累计成交量生成唯一执行号，并按累计成交金额计算佣金/税费后把本次增量落到单笔成交，因此最低佣金只在订单累计口径收取一次。正式券商路径不得自行推导成交序列，必须用券商 execution ID 幂等接收逐笔回报。

`Order.environment`、`broker_order_id`、`broker_status` 和 `broker_last_event_at` 描述外部执行边界。`BrokerOrderEvent` 是不可变接入事实，以用户、券商、环境、外部订单号和 event ID 唯一；原始 payload 哈希用于识别“同 ID 不同内容”，`execution_id` 继续在 `Trade` 层防止重复成交。累计成交量领先时事件以 `pending` 持久化但不得推进账本；前序回报补齐后按累计量自动重放。补齐后仍与订单终态冲突的事件进入 `failed` 并启用 `broker_event_block`，完整账户对账通过后才允许恢复提交。

paper/实盘撤单采用两阶段状态。用户请求只把订单与计划推进到 `cancel_pending`，记录外部撤单请求号和原因，现金/可卖数量预占不变；此后成交回报仍可消耗部分或全部预占，券商最终 `canceled` 回报才释放剩余部分。这样可表达撤单请求在途期间发生成交的正常竞态，不会用本地按钮状态覆盖券商事实。

外部推送边界按 `BrokerConnection` 隔离密钥，对时间戳、完整请求路径和原始 body 做 HMAC-SHA256 验签，并限制允许时间窗；业务 event ID 再提供重放幂等。连接可在受控轮换窗口同时接受当前和上一把密钥，production 不接受全局兼容密钥。传输认证只证明事件来自配置的 adapter，事件仍必须通过连接归属、券商环境、外部订单号、累计成交连续性和状态机校验。

`ReconciliationRun` 冻结同一 `as_of` 的内部预期快照、券商快照和汇总；`ReconciliationIssue` 分别描述现金、可用现金、持仓、可卖数量、活动订单、成交量和剩余量差异。可选的 `execution_window_start..as_of` 声明一段完整券商账单窗口，按 execution ID 核对内部 `Trade` 与券商的缺失/未知成交、外部订单号、数量、成交价、佣金、税费和币种；窗口不能靠“只提交想核对的成交”形成幸存者偏差。重大未解决差异形成 `reconciliation_block` 安全开关，阻断相同组合、券商和环境的新提交；下一次完整对账通过后才自动解除。admin/trader 可把 open 差异标记为 `resolved` 或 `ignored`，但必须保存处置说明、时间和审计记录，且该人工动作绝不能解除安全开关。对账不会静默修改内部事实，修复应通过补摄取券商事件、补账或经审查的差异处理流程完成。

`BrokerAccountBinding` 显式连接一个用户的 `BrokerConnection`、`Portfolio`、内部 `Account` 和券商外部账户号，并保存快照最大年龄、对账间隔、最近快照、最近运行和下次调度时间。绑定创建后在收到首个有效快照前保持可观测的未就绪状态；定时检查发现缺失或过期快照会生成正式 `ReconciliationRun/Issue`，不能只写日志。声明 `account_snapshot_pull` 能力的连接由 Broker Worker 通过独立 connector 主动获取标准化快照；补拉失败必须形成正式阻断差异，不能静默回退陈旧缓存。安全开关按组合、券商和环境聚合：任一启用绑定未通过时保持阻断，单个账户通过不得替其它账户解除阻断。

券商快照以 `coverage` 显式表达现金、持仓、订单和成交是否完整，不能用空数组冒充“已核对且为空”。`BrokerShadowObservation` 在具备 `shadow_mode` 的非模拟连接每次对账后自动生成，保存交易日、覆盖、问题数和通过/部分/失败状态；同一正式交易日只取最后一次观察作为准入证据。

`BrokerLiveAdmission` 是不可变版本化账户准入。活动版本绑定一个 production `BrokerAccountBinding`，仅允许 L2 人工确认，并冻结市场、策略版本白名单、标的白名单、单笔与单日名义金额、IANA 时区时段、最少影子天数、批准依据、审批人和到期时间。吊销在原记录保存时间、人员和原因；恢复必须创建新版本。订单提交不能只检查 `BROKER_LIVE_TRADING_ENABLED`，还必须匹配活动准入及其策略 lineage，并要求最新账户快照四领域完整。

`FxRateRecord` 保存不可变、可版本化的 point-in-time FX 事实。币种对 `USD/CNY = 7.12` 的含义是 1 USD 等于 7.12 CNY；每条记录保存 provider、汇率日期、数值、来源说明、`source_hash`、`known_at` 和 `ingested_at`。正式选择使用 `global_fx_rates` 数据集的 `DataSourceSelection` 优先级；估值只接受已落库的直接币种对或其倒数，不在运行时做三角推导。外币估值必须命中截至估值日、知识截止时间内可见的两个不同汇率日期。最大陈旧期是数据源选择政策：人工源默认 7 天；按周发布上一营业周日度值的 `fred_h10` 为 10 天，且具体 policy 随风险与账本血缘冻结。

组合现金采用独立 `Account.currency` 子账；当前用户可在既有组合下创建 CNY、HKD 或 USD 模拟账户，外币账户创建前必须具备两期正式 FX。新增账户的初始资金写入 `CashMovement(deposit)`，不会仅修改余额而丢失现金流证据。组合摘要把现金和持仓统一换算到 `Portfolio.base_currency` 后再计算权益和暴露，不直接相加不同币种金额。

再平衡按 `RebalanceProposal.base_currency` 汇总多账户现金、持仓价值、目标差额、换手和组合级成本；`RebalanceLeg` 仍保存证券本地 `currency`、本地价格/金额与换算到本位币使用的 `fx_rate`，避免把不同币种原值直接相加。每个币种都必须命中目标日可知的正式 FX 记录，缺失时失败关闭。

当同币种现金和预计卖出净回款不足以覆盖买入时，`RebalanceFxRequirement` 明确保存来源/目标账户、目标币种缺口、预计来源卖出额、正式 FX 记录和证据。关联的 `FxConversionPlan` 再按执行时点冻结参考汇率、保守点差、费用、30 分钟报价有效期、理由和乐观版本；`FxConversionExecution` 以独立幂等键保存一次性结算结果及双边 `fx_debit` / `fx_credit` 现金流水。批准不预占现金，执行时会锁定两个账户并重新校验余额和报价，在一个事务内完成双边记账。当前只允许 simulated 账户；结算后原建议仍保持不可转单，必须重新计算以复核最新现金、行情、风险和订单状态。

每个 `RebalanceLeg.execution_constraints` 冻结：

- 参考价来源、行情记录/提供方、行情日期和价格；
- 目标日交易日历状态与日历记录；
- 当日适用的 `MarketRule` ID、生效区间和完整规则；
- 有正式前收盘与涨跌幅规则时计算的上下限及是否触及边界。

正式日线优先于没有行情日期的持仓缓存价。缺少日历、目标日休市、回退持仓价或交易方向触及涨跌停边界时，腿状态进入 `warning`、建议进入 `review` 并要求人工说明；规则明确 `trading_enabled=false` 时阻断。该证据属于建议计算时快照，订单提交前仍需用最新市场事实重新检查。

`InstrumentTradingStatus` 以永久 `instrument_id` 保存提供方、状态、原因、`effective_at`、`known_at` 和 `ingested_at`。TuShare `suspend_d` 成功完整日覆盖为全部当日有效股票/ETF 建立零点基线，并为日内停牌建立起止状态；修订以更晚知识时间追加，不覆盖历史。订单提交复核只读取在提交时已经可知且已经生效的最新版本，避免未来复牌信息污染历史决策。成功提交的 `Order.submission_market_snapshot` 冻结证券上市期、日历、交易时段、适用市场规则、状态日期/新鲜度和最终判断；`submission_checked_at` 记录复核时刻。

production 的 paper/实盘路径对日历和停复牌证据缺失执行 fail-closed；状态生效日期不是当前当地交易日时同样视为陈旧并阻断。simulated 路径允许在证据尚未接入时继续日常演练，但快照必须明确标记缺失，不得把“没有数据”展示成“确认正常”。阻断决策先回滚批准和资源变更，再在独立事务中保存审计，保证失败也可追溯。

## 风险

### 三层风险检查

1. 目标组合风险：判断目标本身是否违反投资政策。
2. 再平衡风险：判断从当前到目标的路径、换手和流动性。
3. 订单风险：提交前检查价格、数量、现金、重复和券商状态。

`RiskCheck` 保存输入快照和规则版本；`RiskFinding` 使用：

- `PASS`：满足规则。
- `WARN`：允许人工覆盖，但必须记录原因。
- `BLOCK`：不可批准。

风险引擎不只返回布尔值，还应提供限制值、实际值、影响和修复建议。

### 风险快照

`ExposureSnapshot` 和 `StressScenario` 支持单票、行业、市场、币种、因子、相关性、风险贡献、流动性和压力测试。风险结果必须区分用于研究的估算和用于订单阻断的硬规则。当前目标暴露证据使用 `target-exposure-gates-v3`，冻结行业/币种权重、现金币种假设、分类记录 ID、ETF 跟踪指数代理穿透、因子载荷和缺失项；建议计算从不可变目标仓位重建并与该证据逐项比较。

`TargetPosition.industry_exposures` 是行业到证券内部暴露比例的映射，普通股票通常为单个 100% 行业，ETF 可为多个分数型行业。`industry_lookthrough` 冻结解析方法和数据血缘：ETF 只接受供应商正式 `index_code`，再选同 provider、目标日已知且不超过 45 天的指数成分权重，并要求成分行业权重覆盖至少 99.5%。穿透结果用于风险预算和优化器线性约束，但语义始终是“跟踪指数代理”，不是基金实际持仓；没有可靠 PCF 或披露持仓时不得改写该语义。

当前 `RiskSnapshot` 已保存组合、可选目标版本、`as_of`、窗口、回看长度、最小/实际共同观测数、模型版本、输入哈希、总权益、年化波动率、正态单日 95% VaR / ES、风险资产 HHI、持仓、方差贡献、协方差/相关系数矩阵、历史尾部风险、前瞻情景风险、发现项和数据血缘。数据血缘中的 `corporate_action_state` 以 `corporate-action-state-v1` 冻结所选账户截至 `as_of` 的公司行动 ID、权益状态、已应用账本事件 ID、批次分配 ID、券商结算状态及整体哈希。`historical_tail_risk` 在同一共同价格矩阵上分别保存当前/目标固定权重的经验 95% VaR / ES、最差日、分布形态和逐证券场景贡献，并为当前权重保存历史最大回撤；它不会复原盘中路径或预测历史窗口外的事件。`forward_scenario_risk` 用 Student-t 厚尾和 5 日移动区块 Bootstrap 分别生成 20 日路径，保存引擎指标、95%/99% VaR 与 ES、回撤分位、代表路径、逐指标保守包络和可重放 seed；它是组合级零漂移情景占比，不是主观收益概率，也不提供逐证券路径归因。目标快照的价格矩阵覆盖当前持仓与目标证券全集，目标新增证券以零当前权重进入估计。跨币种证券的每个复权价格点先用同一正式 provider 的直接或倒数 FX 换算到 `Portfolio.base_currency`；外币现金和当日持仓估值使用同一选择，快照冻结 provider、换算方法、实际汇率日期和所有 record ID。相同组合、日期、模型和输入哈希幂等复用，已有快照不可原地改写。

再平衡建议冻结目标快照 ID、输入哈希和当前/目标风险投影；同时按风险预算的回看窗口冻结每只证券使用的日线、平均日成交量、参与率、日容量与退出天数，并复制风险快照中的公司行动状态哈希和账本事件 ID。只有 `ready` 快照可以进入硬门禁，`review` 快照不能人工绕过。当前正式门禁要求风险快照与再平衡建议覆盖完全相同且排序稳定的账户集合，并逐项复核聚合现金、持仓和公司行动状态。新增权益、账本事件、批次分配或券商结算即使尚未改变余额，也会使旧建议在批准或转单时失败关闭。风险快照 API 可显式接收 `account_ids`；省略时仍覆盖组合全部账户。

生成服务只支持当日当前持仓，原因是系统尚未保存可重建任意历史时点的风险持仓输入；历史日期不能用今天的持仓伪装回算。跨币种风险要求正式 FX 覆盖完整共同价格窗口，每个证券估值日只能在所选 provider 的明确最大陈旧期内沿用最近汇率；历史不足、数据源停用或币种对缺失会直接拒绝，不使用今天的汇率回填过去。持仓还必须具有永久 `instrument_id`，杠杆导致风险资产权重超过 100% 时也明确拒绝，直到杠杆风险模型接入。

价格矩阵按截至 `as_of` 可知的日线、复权因子和 FX 版本构建，并把最近一期复权价格归一到原始收盘价后按当日正式 FX 估值。复权覆盖不完整或因子非正、共同价格窗口超过 7 个自然日、相关开放数据质量问题存在时，快照进入 `review` 并明确“仅供人工审阅”；只有 `ready` 快照才具备后续自动化使用资格。未绑定目标的快照用于组合监测；绑定 `target_portfolio_id` 的同日 `ready` 快照可作为该目标审批与转订单时的协方差、历史尾部和前瞻情景风险硬门禁证据，单日 VaR 预算取正态与目标历史模拟两者较大值，20 日保守 ES 95% / 权益复用组合压力损失上限。风险快照仍不替代确定性压力预算、提交前现金/库存/市场状态和券商安全门。

## 订单、券商与对账

### `BrokerCredential`

凭证属于单一 `BrokerConnection`，以稳定 `key_name` 区分用途。活动本地凭证只保存版本化 AES-256-GCM envelope、不可逆掩码、`secret_version`、`key_version` 和轮换/重包裹/最近使用时间；数据库不保存主密钥，API 不返回 envelope。每个凭证使用独立随机数据密钥，`connection_id + key_name` 参与附加认证，防止密文跨连接或字段替换。

同名凭证值更新递增 `secret_version` 并记录 `rotated_at`。主密钥轮换只重新包裹数据密钥、更新 `key_version/rewrapped_at`，不改变业务凭证版本。吊销会清除 envelope 与末四位掩码，只保留不可恢复的版本和审计元数据。迁移前外部 vault 引用保持显式 `external-ref-v0`，不得伪装成本地可解密凭证。

### `OrderPlan`

由已经批准的 `RebalanceProposal` 生成，包含一组具有顺序、资金依赖和共同审批上下文的订单意图。不能从前端自由输入绕过目标组合链路；手工交易也要创建明确标记为 `manual` 的建议和理由。

再平衡生成的计划使用 `planned_account_id` 冻结调仓腿已分配的账户。订单批准和提交可以继续接受兼容 `account_id` 参数，但只要计划账户非空，两者必须一致；手工计划保持该字段为空并使用用户当前选择的账户。

交易意图创建时必须把用户输入的 market/symbol 解析为当前有效 `instrument_id`；无法解析时先修复证券主数据，不允许把裸代码带入风控和执行。订单与成交继承该身份，券商 adapter 仅在协议边界使用当时的市场代码。

订单计划也是成本假设的不可变执行边界。计划批准后即使投资政策更新，预占和 simulated 成交仍使用计划冻结的成本模型；需要采用新政策时必须废弃旧计划并重新生成，不能在执行阶段静默换参。

订单计划批准不是复用创建时行情快照。系统必须在副作用发生前执行提交时市场状态复核；复核不通过时计划保持 `risk_checked`，订单和资源预占均不得产生。成功订单保存当次市场决策快照，供执行页、审计和后续券商对账解释“为何当时允许提交”。

### 状态机

```text
draft
  -> risk_passed
  -> awaiting_approval
  -> approved
  -> submitted
  -> partially_filled
  -> filled

任一适用状态 -> rejected / cancelled / failed / expired
```

状态只能由领域服务根据合法事件推进。券商返回通过 `BrokerOrderEvent` 保存原始引用和标准化结果，不能直接覆盖历史状态。

### `BrokerAccountSnapshot`

保存券商账户、现金、持仓、订单和成交在某个时间点的只读快照。内部账本不能把券商 API 的临时响应当作自身唯一事实。

### `ReconciliationIssue`

对比内部账本与券商快照产生：

- 现金差异；
- 持仓数量或成本差异；
- 未知订单或成交；
- 状态不一致；
- 公司行动或费用差异。

差异必须经历 `open -> investigating -> resolved / accepted`，并保存原因和修复动作。未解决的重大差异阻断新的自动提交。

## 绩效与复盘

绩效至少区分：

- 时间加权和资金加权收益；
- 策略、标的、行业、市场和因子贡献；
- 选择、配置、时机和交易成本；
- 计划价格、实际成交和滑点；
- 人工覆盖带来的差异；
- 风控阻止或减少的风险；
- 当前回撤、恢复期和收益集中度。

当前 `PerformanceDaily` 的正式自动模型为 `close-to-close-lot-ledger-v7`。它从绩效日期精确匹配的每日账本快照重建：期末现金和持仓来自冻结快照，期初数量由当日成交及公司行动事件反推，期初/期末证券价值使用前收盘/当日正式收盘，外部资金流取非交易 `CashMovement`。券商零股现金替代只通过实际 `broker_cash_settlement` 计入一次证券收益，未到账零股不加入期末持仓；已结算公告修订只触发人工核对，重建仍冻结原事件，不按新条款重写历史。终止现金结算使证券当日归零且没有新行情时，只允许使用终止前最后一笔官方收盘价作为期初估值，不生成虚构的终止日价格。本位币证券和现金使用 1；外币期初现金与证券按前期冻结汇率换算，期末现金、证券、当日成交和现金流按当期冻结汇率换算。成交净现金必须与交易现金流水相等，组合权益变化必须等于逐证券净盈亏与现金汇兑损益之和，否则不生成结果。逐证券行同时冻结期初/期末本位币市值，以及绩效日当时可知的正式一级行业分类 record、scheme 和来源哈希；缺少分类时明确记为“未分类”，不从当前主数据猜测历史行业。

`PortfolioLedgerSnapshot` 的正式模型为 `portfolio-ledger-eod-v3`，按组合、日期和代次追加。子表冻结账户现金、持仓数量、当日结束时仍开放、当日发生成交开平或公司行动处置的 FIFO 批次，以及每个外币相对本位币的当期/前期 FX 记录、汇率日期和直接/倒数换算方式；血缘额外冻结当日公司行动批次分配 ID。账户与持仓子快照同时保存本币原值、本位币值及 FX record ID。同一输入哈希幂等复用；账本或 FX 发生修订时增加代次，旧快照不可修改。快照只允许从当日当前事实生成，不能把现状回写为过去；重建历史绩效必须精确命中同日最新 `ready` 快照，不使用近邻日期替代。收盘任务先提交快照，再计算绩效，因此行情或 FX 延迟不会让账本证据随失败事务一起丢失。

绩效记录保存模型版本、输入哈希、重建代次和账本快照/账户/持仓/批次/FX/成交分配/成交/资金/日线 ID。逐标的归因是完整可加总的；策略来源使用批次的期初数量、期末数量以及当日开/平批次现金形成跨日可加总归因，无法证明归属的迁移或同步持仓保持未分配。逐币种归因汇总证券净盈亏和现金汇兑损益，并与组合总盈亏对账；市场和行业维度只解释证券盈亏，不把现金 FX 强行分摊到证券。卖出实现以日初收盘为基准，用于日度解释；`TradeLotAllocation.realized_pnl` 使用 FIFO 成本基础，两者都不冒充券商税务收益。

区间分析模型 `performance-review-v7` 不保存可被后续修订冲掉的累计值，而是从区间内 `ready` 日度记录确定性派生。组合净值和月度收益按 `Π(1 + daily_return)` 几何链接，回撤按该 TWR 净值相对历史高点计算；最大回撤恢复期从对应高点算到首次恢复原高点，当前水下时长从最近高点算到区间末日。

市场和行业区间归因按逐证券日净盈亏金额加总，返回净盈亏、费用、覆盖交易日和标的数。`gross_pnl_share` 的分子与分母使用逐证券日净盈亏绝对值之和，用于识别正负抵消后仍然活跃的风险来源；它不是收益贡献率，也不替代需要正式基准权重和分类体系的 Brinson 或因子归因。

`brinson-fachler-carino-linked-v1` 使用投资政策的正式基准和 TuShare `cn_index_weights` 不可变记录。每个绩效日只选择当日日终前已知且不超过 45 天的最近成分权重，以同源正式日线和复权因子计算成分收益，并与组合实际期初本位币行业权重共同形成 Brinson-Fachler 配置、选择和交互效应。区间结果用 Carino 主动收益链接，对账组合复合收益减基准复合收益；未覆盖日期、现金、费用或其他边界留在未解释主动收益。基准与组合权重/收益/正式分类覆盖至少达到 99.5% 才把当日标为 covered，后续权重修订不会回填污染历史归因。

资金加权收益同时保留两种口径。`modified-dietz-date-midpoint-v1` 以期初权益加剩余区间权重现金流为分母，提供稳定的日期级兼容指标。`xirr-intraday-cash-flow-v1` 把期初估值和入金视为投资者流出、出金和期末估值视为流入，使用 `CashMovement.occurred_at` 的实际秒级间隔求年化内部收益率；旧记录没有真实时间时按账本日 12:00 估计并标记，绝不使用导入时间。外币流水使用同日日终账本冻结 FX 并披露该估计边界。求解出现多根时拒绝选择任一结果，底层流水与绩效现金流不一致时失败关闭。日收益仍采用收盘日现金流调整口径，不宣称精确日内分段 TWR。

收益集中度以正收益日为分母，计算前 5 个上涨日贡献占比；同时返回最佳/最差单日和上涨日占比。它用于提示收益是否依赖少数日期，不等同统计显著性或策略容量证明。

年化收益、年化波动、跟踪误差和信息比率至少需要 20 个有效交易日；短样本返回空值，避免把几天的极端波动机械年化成具有误导性的巨大数字。TWR、Modified Dietz、回撤和月度累计值不受该展示门槛影响。XIRR 按定义始终年化，但区间不足 90 天时返回显式敏感性提示，使用者应同时查看非年化 TWR。

区间结束日有效的 `InvestmentPolicy` 决定对比基准。基准收益来自永久证券对应的正式相邻日线收盘，缺失日不跨期拼接、不前值填充；超额收益使用组合净值与基准净值之比，跟踪误差和信息比率只使用同日重叠样本。未配置基准、缺失行情、旧绩效被排除或相邻权益不连续均返回 `partial` findings。

`StrategyHealth` 保存策略健康度、漂移、失效信号和下一次复核时间。复盘只能追加判断和改进动作，不能改写原始运行、订单和成交事实。

## 任务治理

`JobRun` 是所有异步工作的统一运行事实，但不替代领域运行对象。例如一次回测同时存在：

- `JobRun`：队列、租约、心跳、重试和取消。
- `ResearchRun` / `BacktestRun`：策略、数据、指标和研究语义。

二者通过稳定 id 关联。任务成功不等于领域结果合格，领域验收状态必须单独保存。

当前 Python 研究任务通过 `JobRun.domain_run_id -> ResearchRun.id` 建立稳定关联。`ResearchRun` 对每个 `job_run_id` 唯一，初始复核状态为 `pending`，并记录输入、代码、数据快照、环境和结果哈希；任务重复投递不得创建第二条领域运行。

`quality_status` 和 `quality_findings` 保存本次运行的门禁结果，`quality_policy_version` 与 `quality_policy_snapshot` 冻结规则版本和阈值。`personal-medium-low-frequency-v1` 检查数据依赖、有效观测数、交易次数、最大回撤和日均换手：阻断项形成 `blocked`，警示项形成 `review`，全部通过为 `ready`。当前复核状态机为 `pending -> approved | rejected`，已复核运行只能先回到 `pending` 再形成新结论。`review_version` 用于乐观并发控制；批准只允许质量状态为 `ready` 或 `review` 的运行，所有有效状态变化都必须追加审计日志。

## 关键不变量

- 数据快照、策略版本、投资政策和市场规则都不可原地修改历史。
- 相同代码、环境、数据、规则、费用和随机种子应复现相同结果。
- 研究代码不能访问生产券商 secret 或直接提交订单。
- 订单必须追溯到批准的调仓建议；手工交易必须显式记录例外原因。
- `BLOCK` 不可覆盖，`WARN` 覆盖必须审计。
- 批准、提交、撤单、同步和对账必须幂等。
- 券商 event ID 相同但 payload 不同必须报警，execution ID 重放不得重复入账。
- 撤单请求被接受不等于撤单成功；`cancel_pending` 期间预占必须保留且仍可接收成交。
- 外部推送必须通过时间窗和 HMAC 验签，不能使用普通用户登录态充当 adapter 身份。
- 重大现金、持仓或活动订单差异必须阻断新提交，不能边差异边继续自动交易。
- 研究任务成功不等于研究获批；质量门禁失败时不得批准，复核覆盖必须保留版本和原因。
- 页面不能伪造状态；所有状态变化由领域服务处理。
- 外部 provider、券商和优化框架只能通过适配器进入领域层。
- 请求/响应 schema、前端类型、迁移、测试和文档必须同步演进。

运行时组件关系见[系统架构](system-architecture.md)，日常用户路径见[投资决策工作流](investment-workflow.md)。
