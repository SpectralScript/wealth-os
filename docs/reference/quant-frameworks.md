# 量化框架与技术选型

类型：技术参考
状态：维护中
最后核验：2026-07-20
权威范围：外部量化框架的借鉴目标、复用深度、集成边界和选型原则

## 选型原则

WealthQuant 复用成熟框架的算法、接口思想和局部组件，但保持自己的数据、研究、组合、风控、订单和审计领域模型。选择外部依赖时依次判断：

1. 是否改善数据正确性、研究效率、风险控制或真实执行。
2. 是否能以清晰适配器接入，而不接管核心领域模型。
3. 回测和实盘语义是否可验证。
4. 依赖是否活跃、可测试、可替换和可在目标环境部署。
5. 运维成本是否适合个人中低频规模。

任何框架都不能绕过 `DatasetSnapshot`、`InvestmentPolicy`、`RebalanceProposal`、`RiskCheck`、`OrderPlan` 和审计链路。

## 头部平台设计借鉴

| 平台或框架 | 借鉴内容 | WealthQuant 落地方式 |
| --- | --- | --- |
| QuantConnect LEAN | 研究、回测、模拟和实盘共享算法生命周期；事件驱动引擎 | 统一策略接口和事件验收引擎，不完整嵌入 LEAN |
| Microsoft Qlib | 数据、模型、策略、组合构建和执行分层 | 保持预测与组合决策分离；机器学习阶段可选接入 |
| vn.py | EventEngine、Gateway、风控、模拟交易和国内券商生态 | 借鉴 Gateway 合约；按需要使用独立 connector agent |
| RQAlpha | 模块化回测、市场规则、数据源和扩展点 | 借鉴接口和 A 股语义，不作为核心运行时 |
| 聚宽 | 研究、回测、模拟交易的渐进用户流程 | 研究实验室到 PaperBroker 的上线门禁 |
| vectorbt | 快速向量化回测和参数探索 | 作为快速研究引擎，不单独作为实盘验收证据 |

官方参考：

- [QuantConnect LEAN Algorithm Engine](https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/algorithm-engine)
- [Microsoft Qlib](https://github.com/microsoft/qlib)
- [Qlib Strategy 组件](https://github.com/microsoft/qlib/blob/main/docs/component/strategy.rst)
- [QuantConnect 公司行动](https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/us-equity/corporate-actions)
- [QuantConnect 数据归一化模式](https://www.quantconnect.com/docs/v2/writing-algorithms/universes/settings)
- [TuShare 复权行情](https://www.tushare.pro/document/2?doc_id=146)
- [TuShare 分红送股数据](https://tushare.pro/document/1?doc_id=108)
- [IBKR Flex Corporate Actions](https://www.ibkrguides.com/reportingreference/reportguide/corporate%20actionsfq.htm)
- [IBKR Flex Cash Transactions](https://www.ibkrguides.com/reportingreference/reportguide/cash%20transactionsfq.htm)
- [vn.py 项目架构](https://www.vnpy.com/docs/cn/community/info/introduction.html)
- [RQAlpha](https://github.com/ricequant/rqalpha)
- [聚宽 API 指南](https://www.joinquant.com/help/api/guide)
- [vectorbt Portfolio](https://vectorbt.dev/api/portfolio/base/)

## 推荐依赖矩阵

| 能力 | 推荐选择 | 集成深度 | 说明 |
| --- | --- | --- | --- |
| API 控制面 | FastAPI + Pydantic | 核心 | 保留现有技术栈 |
| 业务事实库 | PostgreSQL + SQLAlchemy + Alembic | 核心 | 订单、组合、审计和任务事实 |
| 异步任务 | Celery + Redis | 核心 | 适合个人规模；业务状态不只存 Redis |
| 列式数据 | Parquet + PyArrow | 核心 | 行情、因子、特征和大型制品 |
| 本地分析查询 | DuckDB | 核心 | 直接查询 Parquet，降低数据服务复杂度 |
| DataFrame | Polars / Pandas | 适配 | 新批处理优先评估 Polars，兼容 Pandas 生态 |
| 快速回测 | vectorbt | 适配 | 参数扫描和候选策略探索 |
| 事件回测 | WealthQuant event engine | 核心 | 上线验收和 paper/live 语义 |
| 均值方差与有效前沿 | PyPortfolioOpt | 适配 | 避免自研基础优化算法 |
| 风险平价、HRP、CVaR | Riskfolio-Lib | 按需 | 复杂组合阶段引入 |
| 机器学习研究 | Qlib | 受控适配 | 原生 DatasetH/Model/Recorder/SignalRecord 已接入；组合与订单仍由 WealthQuant 验收 |
| 国内交易连接 | 自有 Gateway / vn.py connector | 按券商 | 核心订单只依赖内部合约 |
| 美股交易连接 | IBKR / 其它 Broker Gateway | 按账户 | 先只读和 paper，再半自动 |
| 前端组件 | Next.js + shadcn/ui | 核心 | 保留现有设计系统 |
| 研究编辑器 | CodeMirror 6 | 核心 | 已用于 Python 策略源码编辑 |
| 金融图表 | ECharts | 核心 | 已用于权益、基准、回撤、交易点位、暴露、热力图和参数比较 |
| 追踪与指标 | OpenTelemetry 兼容方案 | 核心 | 贯穿请求、任务和订单 |

官方技术参考：

- [Celery User Guide](https://docs.celeryq.dev/en/main/userguide/)
- [DuckDB Parquet](https://duckdb.org/docs/stable/data/parquet/overview)
- [PyPortfolioOpt 官方仓库](https://github.com/PyPortfolio/PyPortfolioOpt)
- [PyPortfolioOpt User Guide](https://pyportfolioopt.readthedocs.io/en/latest/UserGuide.html)
- [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib)
- [IBKR API](https://ibkrcampus.com/campus/ibkr-api-page/cpapi-v1/)
- [IBKR Buying Power](https://www.interactivebrokers.com/campus/glossary-terms/buying-power/)
- [QuantConnect Buying Power](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/buying-power)
- [QuantConnect Position Sizing 与现金缓冲](https://www.quantconnect.com/docs/v2/writing-algorithms/trading-and-orders/position-sizing)

订单与组合层必须区分账面权益、可用购买力和活动订单预占。现金账户不得用同一笔可用现金支持多张活动买单；卖出也不得重复使用已被活动订单占用的可卖数量。自动目标调仓应按可证明的活动订单剩余量做净额，并为价格跳空和费用保留现金缓冲；券商回报不完整时继续保守阻断。

个人中低频系统允许在提交前调整目标订单数量，但人工覆盖不能抹掉算法输出。系统分别保存算法原始数量、当前审批数量和版本化调整事件；默认只允许减少风险暴露，任何增加都应回到策略或目标组合重新计算。覆盖后必须重新计算交易成本、购买力和换手，并要求独立记录调整原因与最终批准说明。

多策略组合使用资金袖套隔离策略责任：每个策略只输出自身资金范围内的标准化目标，组合层再按 sleeve allocation 合并永久证券身份。共享证券可以净合并，但必须保留逐策略贡献；组合级集中度、压力损失、现金和换手门禁在合并后统一计算，不能让单个策略直接把信号变成订单。

批量操作只能提升审查效率，不能降低治理粒度。每个建议仍携带独立版本、异常说明和审计事实；服务端必须提供全有或全无的事务语义，避免界面一次操作在后台形成部分批准。批量批准后仍按建议分别生成订单草稿和执行检查，不能跨建议绕过资金与风险门禁。

## 双回测引擎边界

### 快速研究

适合：

- 因子有效性分析；
- 大规模参数初筛；
- 组合规则快速比较；
- 可视化交互探索。

不适合单独证明：

- 复杂订单成交；
- A 股涨跌停、停牌和 T+1；
- 部分成交和现金路径；
- 公司行动；
- 实际券商费用与状态；
- 上线可执行性。

### 事件验收

策略进入 PaperBroker 前必须在统一事件引擎复核：

- 交易日历和时区；
- 市场规则历史版本；
- 订单生命周期；
- 现金、持仓和公司行动；
- 成交、滑点和费用；
- 数据可见时间；
- 目标组合与再平衡；
- 风险检查。

两个引擎输出相同的运行摘要、权益、交易、指标和制品 schema。差异超过策略定义的容忍度时不能上线。

### 公司行动与价格归一化

WealthQuant 采用与 LEAN Raw 模式相同的核心边界：事件引擎在原始价格上显式改变现金和证券数量；研究端才按场景选择前复权或后复权。TuShare `qfq` 会随查询结束日改变历史锚点，因此 API 必须返回锚点因子和公式，不能把“复权收盘价”作为无版本含义的通用字段。

落地约束：

- 标准事件回测只接受 `raw`，公司行动以 point-in-time 公告版本进入事件队列；
- `qfq/hfq` 只用于研究、风险和图形比较，不再叠加现金分红或数量调整；
- 账户权益按 record date 的精确不可变账本计算，不用当前持仓倒推；
- simulated 可自动入账，真实券商余额只由券商事实改变；
- 退市沿用 LEAN 的独立稀疏事件边界，但真实账户不按最后行情强制伪造成交；现金并购、强制赎回或退市现金结算必须由权威文件给出每股现金和日期，使用独立终止事件全量注销证券；
- 券商事实以唯一 transaction ID 保留公司行动数量/金额，并把股息与预扣税、现金替代分开标准化；IBKR Flex 使用官方 `ActionID` 关联 Corporate Actions 与 Cash Transactions，通用结算层不依赖券商描述文本或同日同证券猜事件；
- 缺因子、缺登记日快照、非整股现金替代或修订冲突时失败关闭。

## 组合优化边界

优化器只负责数学求解，不拥有业务政策：

```text
Signals / Forecasts
  -> expected return / covariance
  -> optimizer adapter
  -> candidate weights
  -> InvestmentPolicy constraints
  -> TargetPortfolio
```

必须保留无需优化器的基准方法，例如等权、分层等权、波动率倒数和固定风险预算。复杂模型只有在样本外稳定、成本合理并能解释时才能成为默认。

### 当前可解释组合优化口径

当前生产化候选模型为 `pypfopt-efficient-frontier-min-volatility-v1`。应用服务从当前活动 `TargetPortfolio` 及其同日最新 `ready` 风险快照取得本位币协方差，不让优化器自行选择历史窗口、汇率、分类、因子或业务政策。适配器使用 PyPortfolioOpt `EfficientFrontier` 和 CLARABEL 求解受约束最低方差，并固定源目标现金权重；由于个人中低频系统没有稳定的短期预期收益来源，当前不为追求漂亮回测而伪造收益预测。

候选同时支持：

- 风险资产总权重、单票上下限和非负约束；
- 相对源目标的最大单边换手与 L2 正则；
- 基于冻结分数型行业暴露的相对中性和风险预算行业上限；普通证券通常为单一 100% 行业，ETF 可按正式跟踪指数代理穿透为多个系数；
- 冻结因子载荷上的相对中性及风险预算上下限；
- 币种权重上限和确定性组合压力损失上限。

应用服务把每条约束的来源、优化前后值、允许范围、松弛量和结果写入不可变 `PortfolioOptimizationRun`。输入哈希同时覆盖源目标、风险快照、政策、风险预算、账户集合、行业/因子证据和优化参数；相同幂等键只能复用同一输入。求解不可行、数值异常、候选越界或风险预算波动率仍超限时保存 `infeasible` 诊断，不返回一个看似可用的近似权重。

候选没有执行权限。用户必须核对权重、风险和约束证据并填写理由；采纳只生成新的不可变目标版本，使旧目标正常失效，不计算再平衡、不产生订单。新目标必须重新生成风险快照，后续建议、审批、转单和提交仍经过既有三层风险门禁。该边界对应主流机构平台的“alpha / risk model / portfolio construction / execution”分层，同时保留个人日常操作所需的清晰人工决策点。

### 当前 walk-forward 验收口径

`wealthquant-walk-forward-validation-v2` 使用“训练窗口选参、后续窗口只验证”的日线 walk-forward 方式。训练期可以滚动或锚定扩展，但样本外窗口不能参与参数排序；各 Fold 的样本外日收益几何链接为总样本外收益，重叠训练期收益不计入结果。参数稳定度当前使用各 Fold 选中值的众数占比，适合个人中低频策略对少量可解释参数做首轮稳定性筛查，不替代更高维的敏感性曲面。v1 历史制品不改写，因没有保存双引擎证据而不能按 v2 规则晋级。

成本压力直接放大策略在 `initialize()` 中声明的佣金基点、最低费用和滑点基点；没有声明成本的策略会被阻断，而不是在“零成本”假设下通过。

v2 使用官方 [vectorbt 1.1.0](https://pypi.org/project/vectorbt/1.1.0/) 执行首个双引擎适配：事件引擎先生成规范已成交订单带，`vectorbt-order-replay-v1` 再使用相同成交数量、成交价格、有效费用率和收盘估值独立重放组合记账。`wealthquant-engine-comparison-v1` 默认要求：

- 最终权益相对差不超过 `0.0001`；
- 总收益差不超过 `1 bps`；
- 任一交易日权益相对差不超过 `0.0001`；
- vectorbt 订单数与事件引擎成交数完全一致。

逐 Fold 的引擎和包版本、差异、阈值、检查结果及不支持原因全部冻结。同一交易日同一证券多笔成交等当前无法保持逐笔费用顺序的形态会失败关闭。该适配器证明组合记账和逐日估值语义在容忍度内一致，但信号仍由事件引擎生成，不能把订单重放描述为独立信号复现。

### 当前纯目标权重与快速扫描口径

`wealthquant-vectorized-target-weights-v1` 要求策略显式提供 `build_target_weights(data, parameters)`：

- 输入为按证券组织、使用完整公共交易日索引的只读 OHLCV DataFrame；
- 输出为同一索引的 DataFrame，单证券策略也可返回 Series；
- 输出列必须与请求证券完全一致，权重必须有限、非负、单证券不超过 100%，同行合计不超过 100%；
- `NaN` 表示当天不产生调仓信号，数值 `0` 表示明确清仓；
- 函数不得下单、记录因子或依赖事件上下文；事件路径继续通过 `initialize()`、`run_monthly()` / `handle_data()` 和 `order_target_percent()` 表达同一投资规则。

`vectorbt-target-weight-scan-v1` 把决策日目标权重顺延到下一公共交易日 open，以 `targetpercent` 和 fractional units 对最多 100 组参数执行快速扫描。该阶段只应用比例佣金和滑点，无法精确表达 A 股 100 股整数手、最低佣金和所有逐笔费用，因此只用于候选排序。系统再把最多 20 个短名单候选交给 WealthQuant 事件引擎，按正式整数手、最低费用、现金路径和执行时点精确复排；最终选择以精确结果为准，并同时披露 fast rank / exact rank 及两套成本口径。

选中候选执行三类独立审计：

1. `wealthquant-point-in-time-prefix-audit-v1`：对每个交易日使用截至该日的截断行情和全新代码命名空间重新计算，要求当日权重与完整样本前缀一致，防止 `shift(-1)`、未来窗口或模块状态污染。
2. `wealthquant-target-weight-signal-comparison-v1`：逐点比较纯权重与事件路径记录的 `order_target_percent`，要求证券、决策日、次日执行日和权重在 `1e-8` 内一致。
3. `wealthquant-engine-comparison-v1`：把精确事件订单带交给 vectorbt 重放，继续核对组合记账与逐日估值。

任一审计失败都会阻断双路径契约。通过只证明策略的纯函数路径、事件信号路径和组合记账路径一致，不证明参数具有样本外有效性。扫描使用完整区间选择参数，因此质量政策固定返回 `review` 且 `promotion_eligible=false`；候选必须继续进入 `wealthquant-walk-forward-validation-v2`，不能直接进入 PaperBroker。

### 当前不可变策略版本晋级口径

`wealthquant-strategy-version-promotion-v1` 要求探索与验收证据形成闭环：

- 双路径扫描使用当前纯目标权重、point-in-time、信号比较和订单重放契约，质量状态为 `review` 且已经人工批准；
- walk-forward 使用当前 v2 政策，样本外、正式基准超额、参数稳定度、最高成本压力和逐 Fold 订单重放全部通过，质量状态为 `ready` 且已经人工批准；
- 两条运行属于同一用户，源码哈希、市场、证券范围和数据依赖完全一致；
- v2 各 Fold 的稳定参数众数必须等于探索扫描完成三重审计的最佳参数；不同参数需要对稳定参数重新执行单候选双路径扫描，不能借用另一候选的审计结论。

晋级把源码、稳定参数、数据依赖、两条运行、政策、复核代次、环境/数据/结果哈希和人工说明冻结到用户私有的不可变 `StrategyVersion` 与 `StrategyVersionPromotion`。研究复核重新打开或驳回时自动撤销；production 准入创建和提交都重新解析研究结果和冻结事实，不能靠缓存状态或前端按钮绕过。

vectorbt 会通过 Numba 编译部分路径，NumPy/SciPy 依赖也可能让 BLAS 默认按宿主 CPU 数量创建线程。研究镜像是只读文件系统，且沙箱有严格 CPU、内存和进程数上限，因此运行时固定使用 `/tmp/numba-cache`，并把 OpenBLAS、BLIS、MKL、OMP、Numba、NumExpr 和 Apple Accelerate 线程数设为 1。个人中低频吞吐通过受控 Worker 并发扩展，不在单个沙箱内嵌套数值线程；否则同一输入的耗时和资源占用不可预测，甚至会在加载框架时先于策略代码失败。

### 已接入的协方差风险适配器

当前生产化快照模型为 `pypfopt-ledoit-wolf-base-currency-v2`：

- 使用 PyPortfolioOpt `CovarianceShrinkage(...).ledoit_wolf()` 估计年化协方差，避免直接用短样本协方差产生不稳定风险贡献；
- 应用服务先用同一正式 FX provider 把每只证券的完整历史价格序列换算到组合本位币；直接/倒数方法、实际汇率日期、provider-specific 最大陈旧期和不可变 record ID 全部冻结，任一目标日没有政策窗口内可用汇率时拒绝生成；
- 输入只接受同一日期交集上的完整正价格矩阵、非负且合计不超过 100% 的风险资产权重，以及正的组合总权益；
- 输出年化波动率、正态近似的单日 95% VaR / ES、风险资产 HHI、单资产波动率、方差贡献、协方差和相关系数矩阵；
- 适配器不读取数据库、不拥有投资政策，也不决定订单是否放行；数据选择、point-in-time 截止、复权、持仓估值、状态和审计由 WealthQuant 应用服务负责；
- 模型版本、参数、输入记录 ID、质量问题和输入哈希冻结在不可变 `RiskSnapshot`，依赖升级必须生成新模型版本并重跑固定基线。

VaR / ES 的正态近似适合个人中低频组合的日常容量与风险变化监测，不是极端行情保证。目标绑定的 `ready` 快照现可冻结本位币协方差矩阵并投影目标权重，按风险预算阻断波动率、VaR 和 HHI 越界；压力情景、基于成交量的退出天数和硬性投资政策仍作为独立门禁。任何原始价格回退、行情陈旧或开放数据质量问题都会把快照降为 `review`，不得进入自动风险门禁；FX 历史缺口则直接失败，不用当前汇率回填历史。

同一风险快照还运行 `fixed-weight-historical-simulation-95-v1`，作为不依赖正态分布的伴随模型：

- 使用协方差模型已经审查过的共同日期复权、本位币简单收益矩阵，不另外选择数据源或时间窗口；
- 分别以当前和目标风险资产权重重放历史，每日按固定权重再平衡，未投资现金的日收益固定为 0；经验 VaR / ES 取最差 `ceil(5% × 收益观测数)` 个样本；
- 输出最差日收益和金额损失、偏度、超额峰度、最差 5 个真实场景的逐证券收益/组合收益贡献/损失贡献，以及当前权重路径的峰谷最大回撤；
- 再平衡 `max_daily_var_ratio` 取正态 95% VaR 与目标历史 95% VaR 的较大者，并冻结 `conservative_max_normal_historical_95` 方法证据，避免厚尾组合因单一正态口径被错误放行。

该模型回答“当前历史窗口中的真实日冲击如果按这组固定权重重放，会发生什么”，不回答未来事件概率。每日再平衡假设不会复原盘中交易、税费、流动性冲击或买入并持有的权重漂移；现金收益按 0 也不等同于真实无风险利率。因此经验 VaR / ES 不是极端损失上限。

同一快照还运行 `student-t-and-block-bootstrap-forward-scenarios-v1`，用于覆盖历史单日重放没有表达的期限复合与事件簇：

- 默认期限为 20 个交易日，每个引擎生成 10,000 条路径。Student-t 引擎使用自由度 7，并把方差缩放到 Ledoit–Wolf 协方差投影所得的组合日波动；它允许生成历史窗口未实际出现过的厚尾冲击。
- 移动区块 Bootstrap 从已去均值的组合历史简单收益中按 5 日循环区块抽样，保留短期波动连续性，避免把每个交易日错误视为完全独立。它重采样组合收益，不提供逐证券路径归因。
- 两个引擎都采用零日漂移、现金日收益为 0、固定权重每日再平衡。确定性 seed 覆盖有序价格矩阵、权重、期限、路径数、区块长度和 Student-t 自由度，相同快照可精确重放。
- 每个引擎输出期限亏损及亏损超过 5%/10% 的路径占比、收益 5%/1% 分位、95%/99% VaR 与 ES、最大回撤 95%/99% 分位和代表性最差路径。保守包络对每个风险指标取两个引擎中较高值，不宣称这些指标来自同一条合成分布。

目标快照把保守 ES 95% / 组合总权益写入再平衡证据，并与版本化 `max_portfolio_stress_loss` 比较；超过上限时失败关闭。这里复用既有组合压力损失预算，是为了让同一“可承受期限损失比例”在确定性压力和随机情景间保持一致治理，而不是新增一个界面相似但含义重复的阈值。模型路径占比不是主观概率预测，且不覆盖盘中冲击、成交容量、政策跳跃、税费和券商故障；这些风险继续由确定性压力、流动性和订单前门禁处理。

日常因子门禁采用可解释、可审计的 `WEALTHQUANT_STYLE_RISK_V2`，从正式点时日 K 与复权因子计算 60 日实现波动率、12-1 动量，并相对版本化政策基准计算 252 日市场 Beta。Beta 使用共同日期简单收益的样本协方差/基准样本方差，冻结证券和基准双方血缘；它衡量方向性市场敏感度，不替代相关性、尾部风险或 Barra 多因子模型。历史 `WEALTHQUANT_PRICE_STYLE_V1` 保持原公式重放且不能静默加入 Beta。

研究因子通过 `record_factor()` 输出 `wealthquant.factor-exposures.v1`：每条记录必须包含永久证券身份、日期、代码、名称、公式、观测数和 zscore 载荷。策略不能提供可信标签；研究服务会从冻结日线与正式复权因子生成下一交易日收盘到收盘收益，并冻结两端行情和复权血缘。研究运行先经过点时数据质量、稳定性、换手和容量门禁，再由用户批准；正式发布逐日校验对象哈希、共同因子覆盖、至少 3 个横截面观测、均值接近 0 和标准差接近 1，然后生成不可覆盖的 `FactorModelRelease`。

因子风险采用适合个人中低频场景的可解释两阶段模型：

1. 每个载荷日以证券下一交易日收益为因变量，以截面 zscore 载荷、正式 point-in-time 分类控制和截距为自变量做加权最小二乘。默认权重为过去 20 个可见交易日成交额均值的平方根，避免超大市值证券完全主导回归，同时比等权更贴近可交易容量；不足 5 个有效成交额观测时该期不伪造权重。每个分类组独立编码一个参考类别，并把该组类别收益中心化为截面权重和为零，避免截距与全套虚拟变量共线。当前正式组包括 TuShare 行业、市场主数据 ISO 国家代码，以及从 primary provider 点时财务记录形成的 ROE 盈利能力和资产负债率杠杆固定区间。每组必须全截面覆盖、体系一致、至少两个类别且每类至少两只证券；单一类别记为 `not_applicable`，缺失或稀疏组记为 `not_available`，不会静默退出全部模型。每期最低样本数随因子和所有有效虚拟变量数量增长，并额外保留残差自由度；发布冻结有效样本量、截面大小、每组参考类别/类别收益、截距、R² 和残差波动。
2. 至少 20 期合格因子收益后，使用 scikit-learn `LedoitWolf` 对因子收益矩阵做收缩协方差估计并按 252 个交易日年化，同时输出期望收益、波动和相关系数。每只证券的回归残差方差至少需要模型规定的有效观测，再按 20 个观测的先验强度向同一发布版本横截面中位数收缩，形成可审计的年化特异波动率；当前组合特异协方差采用对角假设。
3. 目标组合以冻结载荷的权重和形成组合因子暴露 `b`，因子方差为 `bᵀFb`，特异方差为 `Σwᵢ²σ²εᵢ`，完整建模方差为二者之和。界面分别展示因子贡献、逐证券特异风险贡献、因子/资产方差比例和建模/资产方差比例。后两项是尺度与覆盖诊断，不宣称为统计学样本内 R²，也不替代压力测试或资产协方差门禁。

### 已接入的 Qlib 原生研究适配器

`microsoft_qlib_native_v0.9.7` 只负责冻结样本上的机器学习训练和预测：

1. 应用服务先按永久证券身份和点时数据依赖生成不可变快照；沙箱从快照构建 MultiIndex DataFrame，计算 9 个版本化价量特征，并逐交易日执行 3 倍 MAD 去极值和 z-score。
2. 请求显式声明 train、valid、test、预测期限和 purge。服务既校验配置日期互不重叠，也按实际观测交易日检查分段隔离，避免周末或休市让名义间隔掩盖标签泄漏。
3. Qlib 0.9.7 使用 `StaticDataLoader`、`DataHandlerLP`、`DatasetH`，模型只允许 Ridge 或受控 LightGBM 参数；运行在临时 MLflow experiment 中，通过 `Recorder` 和 `SignalRecord` 取得测试集预测。
4. 系统不保存 `params.pkl`。Ridge 导出系数与截距 JSON，LightGBM 导出 `Booster.dump_model()`；预测、分段、Recorder 元数据、模型状态、结果、快照和日志分别形成不可覆盖制品。
5. 测试预测按日期重新标准化为永久身份因子载荷。沙箱内 label 仅供 Qlib 拟合；应用服务会用正式复权、成交额权重和 point-in-time 分类重新生成发布口径，外部字段不能覆盖系统证据。

该运行固定为 `promotion_eligible=false` 和质量状态 `review`。IC/Rank IC 是模型研究证据，不是交易收益；发布因子仍需人工批准，形成策略还必须执行 WealthQuant 双路径扫描、walk-forward、成本压力和事件引擎验收。部署使用独立、固定 pyqlib 0.9.7 的无网络镜像，API/Worker 不接收 `provider_uri`、`module_path` 或任意 Qlib 类配置。

Qlib DataFrame/MultiIndex 可导出 CSV 或 Parquet，再由 `wealthquant-qlib-factor-converter-v1` 完成永久身份映射、MAD 去极值、逐日 zscore、外部 label、可选截面权重、可选行业分类、额外多组分类控制和源行哈希转换。外部分类证据明确标记为 `external_review`，不会冒充系统正式主数据；外部权重也必须为有限正数并进入制品血缘。转换结果只能附加到当前用户批准前的已完成研究运行，自动进入 `review`，并继续经过相同的 `factor_exposure_records → target_position_factor_exposures → RiskBudget → RiskSnapshot` 契约。Qlib、Alphalens 或 Notebook 不能直接写生产风险表；模型内容、转换器版本或历史结果变化必须产生新研究运行和新 `model_code`，历史目标继续绑定原始载荷。具体命令见[本地开发](../development/local-development.md#qlib-外部因子制品导入)。

当前因子收益回归的正式行业控制仍使用 TuShare A 股行业体系；国家控制来自 `Market.country_code`，盈利能力和杠杆控制来自 `cn_a_finance_basic` 的不可变点时记录。ROE 分为亏损、低、中、高四档，资产负债率分为低、中、高三档；区间和最长 550 天财务时效均为版本化模型语义，不能随界面配置静默变化。目标风险与优化器另已支持 `cn_sw_industry_membership`，并能把具备正式 `index_code` 的 ETF 按同源指数权重代理穿透为分数型行业系数。指数代理不等同于基金实际持仓；覆盖低于 99.5% 或权重超过 45 天时失败关闭。正式 GICS provider，以及基于每日 PCF/披露的 ETF 实际持仓口径仍是后续能力，绝不以证券名称或当前分类猜测历史行业。

持有期绩效归因复用同一不可变发布版本，但与风险预测严格分开：每个已对账交易日用期初实际证券市值占组合权益的权重聚合冻结载荷，再乘对应 `return_date` 的发布版因子/行业收益；截距单列，实际组合日收益与模型项差额保留为未解释收益。区间贡献采用 Carino 几何链接，保证因子、行业、截距和未解释项之和精确等于区间 TWR，避免把日贡献简单相加后与复合收益失配。该结果是 `retrospective_frozen_release` 事后解释，发布日可能晚于被解释区间；它不冒充决策时点可用信号，也不把特异收益、交易、费用或汇兑残差命名为 alpha。

Brinson 主动收益归因使用 Brinson-Fachler 日度公式。行业配置效应为 `(wₚ-wᵦ)×(rᵦ行业-rᵦ组合)`，选择效应为 `wᵦ×(rₚ行业-rᵦ行业)`，交互效应为 `(wₚ-wᵦ)×(rₚ行业-rᵦ行业)`；现金作为明确行业参与组合权重闭合，不虚构基准现金权重。每日结果以 Carino 主动收益链接到区间“组合复合收益减基准复合收益”，而非简单加总日贡献。基准权重、成分复权收益和正式行业均按逐日知识截止时间取不可变证据，覆盖不足的差额只进入 residual，避免把缺失数据误判为配置或选股能力。

资金加权收益采用“双口径、同证据”模式。Modified Dietz 继续提供稳定的日期中点近似，便于与旧日度账本比较；`xirr-intraday-cash-flow-v1` 则按投资者视角排列期初估值、外部入出金和期末估值，以实际秒数除以 365 年化。求解器在 `log(1 + rate)` 空间有界扫描全部变号区间，再以二分收敛；没有根或多个根都不输出任选收益率。真实时间缺失、外币只有日终冻结 FX、底层流水与日度绩效不一致分别进入结构化状态或 finding，因此 XIRR 的“精确”仅指可证明的现金流时间与数学间隔，不夸大为日内资产估值或盘中 FX 精度。

## 券商框架边界

所有券商实现内部 `BrokerGateway`，不向核心服务暴露供应商 SDK 对象。合约覆盖：

- 账户、现金和持仓快照；
- 下单与撤单；
- 订单和成交查询；
- 市场连接和交易权限状态；
- 原始回执引用；
- 幂等和错误分类。

若券商 SDK 只能运行于 Windows 或特定桌面环境，使用独立 connector agent。agent 只开放窄接口并使用独立凭证；研究 Worker 和 Web 不接触券商 secret。

## 明确不采用

### 不完整嵌入单一量化平台

完整嵌入 LEAN、RQAlpha、Backtrader 或 Qlib 会让平台自身的证券、数据、组合和订单模型与本项目领域模型竞争。只复用有明确收益的组件和设计模式。

### 不自研成熟数值库

均值方差、HRP、CVaR、统计检验和基础指标优先使用成熟库，并在适配层固定输入、输出和版本。

### 不提前引入重型基础设施

默认不使用 Kafka、Kubernetes、服务网格和 ClickHouse 核心存储。出现经测量的吞吐、隔离、查询或高可用需求后再评估。

### 不让大语言模型进入订单主链

LLM 可以辅助解释、检索、报告和代码建议，但其输出必须结构化、可引用并经过人工审核；不能直接生成可提交订单或修改风险政策。

## 依赖升级规则

- 锁定生产依赖版本和研究镜像。
- 升级后用固定 `DatasetSnapshot` 重跑基准策略。
- 对比指标、交易、订单数量和数值容差。
- 影响随机数、优化器或 DataFrame 语义的升级必须产生新的 `environment_hash`。
- 外部框架不可用时，核心账本、订单、审计和恢复能力仍应可运行。
