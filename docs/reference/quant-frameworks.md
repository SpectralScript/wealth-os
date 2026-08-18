# 量化框架与技术边界

类型：技术选型参考
状态：维护中
最后核验：2026-08-15
权威范围：量化研究可复用框架、运行契约和明确不采用项

本文是正式投资政策在 WealthOS 产品集成侧的技术参考。特征、标签、算法、回测和第一代配置的核心实现迁入独立 WealthQuant；本页只说明 WealthOS 需要的结果、适配和安全边界，不拥有投资范围、人工批准或生产采用语义。迁移完成后，详细框架选型由 `wealth-quant` 文档维护，本页收敛为兼容入口。

## 选型原则

WealthQuant 复用成熟框架完成数值计算、快速实验或标准评估，并拥有量化 Snapshot、Run、模型技术制品和回测事实；WealthOS 通过公开契约引用这些结果，拥有平台任务、人工采用、真实组合、决定和审计。

选择依赖时依次判断：

1. 是否解决当前代表性样本中的真实问题。
2. 是否能够固定版本并在隔离环境复现。
3. 是否能使用显式输入输出，而非接管数据库和运行时。
4. 是否能保存费用、日历、基准、随机种子和产物证据。
5. 是否避免把框架的交易执行能力带入产品。

## 当前可复用能力

| 类别 | 候选技术 | 用途 | 边界 |
| --- | --- | --- | --- |
| 表格与数值 | pandas、NumPy、SciPy | 数据变换和确定性计算 | 输入输出需 schema 与版本 |
| 列式查询 | DuckDB、Arrow、Parquet | 冻结数据查询和制品 | 不作为业务事实库 |
| 快速回测 | vectorbt | 参数初筛和独立记账对照 | 不能代表可交易性或自动晋级 |
| 事件回测 | 仓库现有事件引擎 | 正式成本、整数手和时序复核 | 只生成模拟证据，不连接券商 |
| 组合优化 | PyPortfolioOpt/CVXPY | 约束候选与敏感性分析 | 只输出建议候选 |
| 机器学习研究 | Qlib 等受控适配 | Dataset/Model/Recorder 研究 | 固定镜像、无任意 provider 或 pickle 入库 |
| 绩效与风险 | empyrical/quantstats 等局部算法 | 指标交叉核验 | 权威公式、口径和 Decimal 结果由领域层定义 |

具体已安装版本以 lockfile、镜像和运行产物为准，不在本文维护易变版本号。

## 第一代中低频目标规格

第一代按以下蓝图建设；其中市场、链路、模型角色和验证纪律是目标架构，数值、权重和阈值是必须版本化、实测并由用户采用的默认配置。

| 项目 | 第一代目标 |
| --- | --- |
| 市场与频率 | A 股日频；全市场计算环境，动态可投资股票池训练和选股 |
| 更新与持有 | 每日数据/风险更新，每周常规纸面再平衡；核心持有 15—40 个交易日 |
| 预测周期 | 5 日时机、20 日核心、40 日中期确认 |
| Universe | 每日约 1,000—2,000 只，默认按过去 60 日中位成交额保留约 1,500 只 |
| 训练资源 | 默认五年、约 100—180 个生产特征；资源充足后比较八年 |
| Alpha | ElasticNet/Ridge 基线；LightGBM regression + ranking 主力 |
| 挑战者 | CatBoost；核心链稳定后再单独研究小型 TCN/GRU/Transformer、多任务和 Meta-learning |
| 风险 | 未来波动、未来 MAE、下侧分位、流动性和拥挤独立预测 |
| 自适应 | Regime Router × 20/60/120 日可靠度 × 稳定性，并受模型一致性和 OOD 限制 |
| 组合 | 排名、预测风险、行业/主题/相关性/流动性约束、换手与成本形成 PaperPortfolio |
| 执行 | T 日收盘后生成信号，最早 T+1 可交易价格加保守滑点；只供人工确认 |

LightGBM 的 `lambdarank` 和 `quantile` 分别用于排名和下侧分位候选；Qlib 只作为松耦合研究组件，不是事实库、产品壳层或执行内核。

## 特征与指标基线

特征流水线固定为“时间滞后 -> 异常值处理 -> 缺失标记 -> 横截面 Rank/Z-score -> 必要的行业与市值中性化 -> FeatureSnapshot”。同时保留不完全中性化的风格敏感特征和用于同行业选股的中性化特征，不能把真实风格全部消除。

| 层次 | 第一代特征目录 |
| --- | --- |
| 市场 | 指数收益/均线斜率/价格相对均线、Breadth20、20 日实现与下行波动、VolatilityRatio、成交额分位、Dispersion20、平均相关性、成交集中/热门行业占比、跌停/跳空/下行偏度、风格价差 |
| 风格 | Small-Large、Growth-Value、HighBeta-LowBeta、Momentum-Reversal、Quality-LowQuality、Cyclical-Defensive 的 5/20/60 日相对收益、趋势斜率、波动、拥挤和持续性 |
| 行业 | IndustryRS20、IndustryBreadth20、MomentumAcceleration、VolumeExpansion、Dispersion、FundamentalBreadth、ValuationZ、EventPulse、Crowding |
| 个股动量 | Return5、Return20、Return60、Return120、IndustryExcessReturn20、MarketExcessReturn20 |
| 趋势质量 | 均线斜率、趋势拟合优度、高低点结构、回撤深度/恢复速度、上涨持续性、涨跌日成交结构 |
| 五日時机 | PullbackDepth、DistanceFromMA20、DistanceFromRecentHigh、ShortTermOverheat、GapRisk、RecoveryStrength |
| 流动性 | 成交额历史分位、换手率、量价相关性、涨跌日量比、成交额趋势、冲击成本近似、连续无成交风险 |
| 风险 | Realized/Downside Volatility、ATR、MaximumDrawdown、Beta、ResidualVolatility、GapFrequency、LimitRisk、LiquidityRisk、TailSkew |
| 基本面 | 收入/营业利润/归母净利/经营现金流/研发增长；ROE、ROIC、毛利率、营业利润率、现金流/净利、应计、存货/应收、杠杆和利息保障；各项改善；PE/PB/PS/EV-EBITDA/FCF Yield 的行业和自身历史分位 |
| 盈利质量 | NonRecurringProfitRatio、CashProfitGap、ReceivableGrowthGap、InventoryGrowthGap、SubsidyDependence、InvestmentIncomeDependence |

代表性环境定义包括 `Breadth20 = Count(Close > MA20) / Count(Tradable)`、`Dispersion20 = Std(CrossSectionalReturn20)` 和 `VolatilityRatio = RealizedVol20 / RealizedVol120`；代表性趋势质量为标准化趋势斜率乘拟合优度再减回撤惩罚。风险解释同时查看 `Alpha / PredictedRisk` 与下侧收益分位，不能把低历史波动等同于低风险。

一级行业使用中国股票市场的稳定行业口径；AI、机器人、光模块等跨行业概念作为专题标签，不伪装成一级行业。

## 标签、训练表与样本权重

5/20/40 日分别生成 `FutureReturn_h`、`MarketExcessReturn_h`、`IndustryExcessReturn_h`、`CrossSectionalRank_h`、`FutureVolatility_h`、`FutureMAE_h` 和 `LowerQuantileReturn_h`。`FutureMAE` 从 T+1 模拟进入时点计算到预测期末；20 日核心同时保留横截面排名和收益量级：

```text
RankLabel20 = DailyRank(FutureReturn20 - MarketReturn20 - IndustryEffect20)
ExcessReturn20 = FutureReturn20 - BenchmarkReturn20
```

训练表最小结构为 `trade_date`、`symbol`、`universe_id`、`feature_version`、特征列、`label_rank_20`、`label_return_20`、`label_mae_20`、`label_q10_20` 和 `sample_weight`，主键为 `(trade_date, symbol, dataset_version)`。

样本权重遵守：各交易日总权重接近；陈旧数据只能温和衰减；不可交易或极端流动性样本从可投资标签中排除；不能按未来极端收益事后删样本；训练与回测共用同一动态 Universe 规则。

## Context、专家与动态集成

市场状态由可解释规则、风险概率和潜在状态证据组合：

| 状态 | 解释 |
| --- | --- |
| M1 | 广泛趋势上涨 |
| M2 | 上涨但参与度收窄或进入后期 |
| M3 | 结构轮动与震荡 |
| M4 | 高波动转换或混沌 |
| M5 | 下跌趋势或风险释放 |

规则读取趋势、宽度、波动、流动性、离散度、相关性和极端风险；Logistic Regression/LightGBM 预测未来 10—20 日大回撤、市场波动和宽度恶化概率；HMM/GMM/聚类只作辅助。StyleState 至少表达 size、valuation、beta、momentum 和 quality 维度及 SMALL/LARGE、GROWTH/VALUE、HIGH/LOW、STRONG/WEAK、HIGH/NEUTRAL/LOW 等受控值，并影响特征/模型权重、行业选择和风险上限。行业层使用规则 + Ridge + 小型 LightGBM，输出 IndustryAlpha、Trend、Breadth、Risk 和 Crowding。

股票专家固定分层为 Linear Alpha、Tree Alpha、Trend Quality、Pullback Timing、Fundamental Improvement 和 Event Intelligence；风险专家独立输出 `PredictedVol20`、`PredictedMAE20`、`PredictedReturnQ10_20`、LiquidityRisk 与 CrowdingRisk。Event Expert 初期只增强决策和研究，积累足够历史后才可提议进入 Alpha 训练。

Regime Router 的方向性默认如下，数值权重进入版本化 RouterConfig：

| 专家 | M1 | M2 | M3 | M4 | M5 |
| --- | --- | --- | --- | --- | --- |
| 横截面 Alpha | 高 | 高 | 中高 | 低 | 极低 |
| Trend | 高 | 中高 | 低 | 低 | 极低 |
| Timing | 中 | 高 | 高 | 中 | 低 |
| Fundamental | 中 | 中 | 高 | 中 | 中 |
| Event | 中 | 中 | 中 | 低 | 只处理风险 |
| Mean Reversion | 低 | 低 | 中高 | 低 | 禁止常规启用 |
| Risk Penalty | 正常 | 提高 | 提高 | 很高 | 最高 |

`FinalWeight = BaseWeight(Regime) × Reliability × Stability`。可靠度读取 RankIC20/60/120、ICIR、TopQuantileSpread、AfterCostReturn 和 Calibration，并限制在基础权重附近；模型输出统一到 0—100 后计算 Agreement。缺失率、PSI、极端值、市场波动分位、叶节点/预测分布和行业暴露出现 OOD 时，降低 Confidence 和总风险预算、停止新增候选晋级并触发人工复核。

## 门控、评分与第一版阈值

DecisionCandidate 依次经过系统门控（数据、版本、极端漂移、生产失败）、证券资格门控（停牌、不可交易、流动性、关键数据、风险警示、未处理重大事件）、机会门控和组合门控（市场预算、行业集中、相关性、当前持有、换手、流动性、单股风险）。

```text
Opportunity = w1*Alpha + w2*Industry + w3*Trend + w4*Fundamental + w5*Timing + w6*Event
RiskPenalty = v1*DownsideRisk + v2*Volatility + v3*LiquidityRisk + v4*Crowding + v5*EventRisk
DecisionValue = Confidence*Opportunity - RegimeRiskMultiplier*RiskPenalty
Confidence = DataQuality * ModelAgreement * RegimeSupport * ModelStability * OODAdjustment
```

所有分项先映射为共同 0—100 标度。第一版回测默认阈值为：

- `REVIEW_ENTRY`：M1/M2/M3、Alpha20Percentile ≥ 90、IndustryScore ≥ 65、Confidence ≥ 0.70、TailRiskPercentile < 75、Trend 非 BROKEN 且无 Hard Veto。
- `REVIEW_INCREASE`：Alpha20 保持高位、5 日时机转好、行业未恶化、风险未上升且 Agreement 提高；价格上涨本身不是增加理由。
- `HOLD_REVIEW`：Alpha20Percentile ≥ 60、核心失败条件未触发、风险未进入红色。
- `NO_INCREASE`：中期 Alpha 高但短期过热、拥挤、尾部风险或模型分歧上升。
- `REVIEW_REDUCE`：Alpha20Percentile < 50、行业明显下降、结构破坏、TailRiskPercentile > 80、Human Thesis 被证伪或进入 M4/M5 中出现多项。
- `EXIT_CANDIDATE`：重大财务/治理风险、Hard Veto，或低 Alpha 与结构破坏并存，或投资假设明确失败。

采用滞回：进入默认前 10%，保持默认前 40%，退出默认后 50% 且伴随风险或趋势恶化。上述阈值只用于第一版回测和纸面校准，生产采用仍需用户批准。

## PaperPortfolio 与风险预算

市场状态内部总风险预算默认 M1=1.00、M2=0.70、M3=0.50、M4=0.25、M5=0—0.10；它不等于真实账户股票仓位。构建顺序固定为资格过滤、候选排名、风险调整、行业/相关性约束、换手惩罚和目标 RiskUnit。

第一版使用 `RawWeight_i = max(DecisionScore_i - Threshold, 0) / PredictedRisk_i`，再应用单股、行业、主题集中、相关性、流动性和总预算上限。目标纸面持有约 12—20 只，实际数量结合 Alpha 集中、行业分布、相关性、市场状态、流动性和人工管理能力。

后续优化目标为 `alpha'w - lambda_r*w'Sigma*w - lambda_t*|w-w_prev|_1 - lambda_c*sum(w_i^2)`，约束 `0 <= w_i <= w_i,max`、`sum(w_i) <= B_regime` 和行业暴露上限；Sigma 使用 Ledoit-Wolf 等收缩估计，不直接使用裸样本协方差。每周常规再平衡，每日只因硬风险或重大事件请求人工复核。

## 每次运行必须冻结

- DatasetSnapshot/Release 和数据时间范围。
- `as_of`、`known_at`、时区、交易日历和复权口径。
- 代码 commit、策略/因子版本和依赖镜像。
- 参数、随机种子、初始资金、费用、滑点和基准。
- 运行环境、资源限制、产物清单和哈希。
- 日志摘要、失败分类和可重跑 fingerprint。

缺少上述信息的历史结果只能标记为 legacy/read-only，不能按新政策晋级。

## 验证层次

1. 数据质量：覆盖、PIT、复权、未知证券和异常值。
2. 代码契约：输入输出 schema、有限值、确定性与隔离。
3. 回测语义：执行时点、费用、整数手、现金和公司行动。
4. 样本外：walk-forward、稳定性、成本压力和基准。
5. 独立对照：在口径一致时使用第二实现重放或核验。
6. 人工评估：容量、解释性、适用范围、失效条件和风险。

时间切分必须保证训练早于验证/测试，并根据最长标签与执行滞后设置 purging/embargo gap；最长标签为 40 日时，第一版 `gap >= 40 个交易日 + 执行滞后`。内层只允许少量预定义参数组合，外层窗口记录 Rank IC、ICIR、Top 分组成本后收益、换手、回撤和暴露；实验登记同时保存 `trial_count`、选择理由与拒绝理由。最终保留集从未参与选择，看到结果后继续调参就不能再称为样本外；之后还需连续 PaperPortfolio 运行。大量比较时评估 Deflated Sharpe、PBO 或其它适合的多重试验/选择偏差修正，不能只挑最高 Sharpe。

正式回测必须覆盖 T+1 或明确人工执行时点、涨跌停/停牌、复权与公司行动、ST/风险警示、退市与上市初期、动态 Universe、手续费/滑点/换手成本、公告实际可得时间和历史行业成员。T 日收盘后才可得的数据绝不能假设按 T 日收盘成交。

生产模型使用 Champion/Challenger：挑战者只有在多个样本外窗口、成本压力、参数扰动、多市场环境和连续纸面运行中稳定优于基线，才可由用户晋级。每个模型版本保留数据、特征、代码、镜像、训练区间、验证报告、部署时间和上一冠军引用。

## 自适应与监控边界

- 短周期由市场/风格环境在已批准边界内调整专家基础权重。
- 中周期由 20/60/120 日可靠度、校准和稳定性有限幅度调权，不允许近期赢家获得无约束权重。
- 长周期通过滚动重训和人工批准的特征/规则改进更新。
- 每日监控特征缺失与分布、PSI、极端值、市场波动分位、预测/叶节点分布、模型一致性和暴露变化；OOD 时降低置信度、纸面风险并停止自动晋级候选。
- 训练、推理、路由、候选和纸面组合使用不同 ProgramRun/Artifact；任一程序成功不改变模型采用或投资决定。

## 参考依据

- [Qlib Workflow](https://qlib.readthedocs.io/en/stable/component/workflow.html)：数据、模型、信号分析、回测与记录的松耦合工作流。
- [scikit-learn TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)：时间顺序切分与 `gap` 参数。
- [LightGBM Parameters](https://lightgbm.readthedocs.io/en/stable/Parameters.html)：`lambdarank`、`quantile` 等目标。
- [TuShare 财务报表接口示例](https://tushare.pro/document/2?doc_id=44)：`ann_date`、`f_ann_date`、报告期、报表类型和更新标识等 PIT 输入字段。
- [Empirical Asset Pricing via Machine Learning](https://www.nber.org/papers/w25398)：线性、树和神经网络在横截面风险溢价中的比较，以及非线性交互、动量、流动性和波动的重要性。
- [The Probability of Backtest Overfitting](https://scholarworks.wmich.edu/math_pubs/42/) 与 [The Deflated Sharpe Ratio](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf)：大量试验、选择偏差和非正态下的回测证据修正。
- [scikit-learn LedoitWolf](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.LedoitWolf.html)：收缩协方差实现及原始方法引用。
- [FinGPT: Democratizing Internet-scale Data for Financial Large Language Models](https://arxiv.org/abs/2307.10485)：金融文本异构、低信噪比和强时效场景的数据中心路线。

程序通过只表示验证契约通过，不表示策略应被使用。模型/策略晋级始终需要用户批准。

## 隔离边界

- 固定、无网络的研究镜像优先。
- Worker 不接收生产数据库、Redis、JWT、云密钥或外部连接凭证。
- 输入是冻结数据，输出是受限 JSON/CSV/Parquet/文本产物。
- 禁止路径穿越、动态安装、任意模块、未经验证的 pickle 和隐式全局状态。
- 资源、时间、文件数量和输出大小必须有上限。

## 明确不采用

- 不将 Zipline、LEAN、Qlib 或其它框架作为 WealthOS 的事实库或产品壳层。
- 不使用框架自带 broker/live trading 连接。
- 不把近似向量化结果包装为正式可执行结果。
- 不以单次样本内最优结果替代样本外和稳定性证据。
- 不让 Notebook 或研究进程直接写组合、风险或决策事实。
- 不从量化结果生成券商订单或自动下单。

## 结果进入产品的方式

```text
Experiment / BacktestRun
  -> ModelEvaluation
  -> 用户批准 StrategyVersion / FactorVersion
  -> 作为研究、风险或 AdjustmentProposal 的版本化输入
  -> 用户作出 Decision
```

每次引用保存原运行、模型版本、数据快照和适用范围。被取代版本继续可重放，不静默重算历史决策。
