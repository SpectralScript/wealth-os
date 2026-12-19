# 上线策略的代码与数据分工

[上线清单](../../strategies/README.md)和[名称表](../../strategies/names.md)仅由正式发布登记生成。红利股债配置保留两个独立月榜版本和五股核心复选及其两个融资子版。

| 职责 | 位置 |
|---|---|
| 量化算法、候选谱系和研究回测 | [WealthQuant 策略库](../../../wealth-quant/src/wealth_quant/strategy/series/) |
| 策略代码、正式名称和发布范围 | [发布登记](../../apps/api/app/domain/strategy_release.py) |
| 受管行情、周包和固定回放输入 | [红利数据适配](../../apps/api/app/infrastructure/wealth_quant/series/dividend/) |
| 目标发布、实盘与回放适配 | [红利运行服务](../../apps/api/app/services/strategy_runtime/dividend/) |
| 调度、账户与操作核验 | [运行日程](dividend-ops.md)和[操作说明](dividend-manual.md) |

## 计算与业务边界

WealthOS 通过进程内 Python 公共接口单向调用 WealthQuant。开发使用相邻源码工作树，生产按不可变制品验收。禁止把量化库部署为独立服务，禁止量化库反向加载应用、连接业务数据库或写入真实账户。

| 工作环节 | WealthQuant 计算职责 | WealthOS 业务职责 |
|---|---|---|
| 数据输入 | 在已授权输入上检查日期连续性，拼接历史行情和权益事件 | 核验用户与数据源权限、契约、摘要、交易日历和版本链 |
| 周目标 | `api.dividend_roll` 识别已完成交易周，计算排名、周位和参考账本，校验权重、行业与因子，生成实盘和历史周目标 | 读取受管行情与种子，提供隔离工作副本，核对锚点后原子发布 |
| 执行与权益 | `api.dividend_manual` 计算计划，`api.dividend_g4_core` 折算登记日权益并结算影子账户 | 获取本人已确认持仓、可卖库存和实际授信，保留人工干预、成交确认、账务与审计 |
| 历史回放 | `backtests.dividend_history` 选择结算模型，统一年化和回撤口径 | 核对上架范围、账户类型与受管输入，按请求加载回测模块，向界面返回结果 |
| 名称和上线 | 维护内部代码、机制、父子谱系和研究证据 | 维护上架清单、正式名称、展示范围、调度和停用 |

### 盘前核验与人工调整

1. WealthOS 的 `infrastructure/wealth_quant/series/auction.py` 从受管行情读取涨跌停、停牌、风险警示和权益事件。`services/strategy_runtime/preopen.py` 汇总核验结果、人工调整与 ETF 待核对事项，记录拦截原因和重试状态。
2. WealthQuant 的 `api.execution` 统一处理账户初始化、金额取整、申报单位、报价范围、融资拆单与缩单。每个系列显式传入自身费率规则。跨系列计算从公共入口调用，禁止通过其他系列的组合模块转取。
3. WealthOS 的 `domain/resonance_controls.dividend_budget` 选取生效委托对应的费率账户、可用现金和授信事实。盘前核验与人工调整均调用 WealthQuant 的 `api.dividend_manual.auction_budget`。核对拆单明细时使用 `api.dividend_credit.execution_rows`，按实际分笔计费。

### 收益图表的指数对比

历史回放与实盘跟踪通过 `/api/v1/market-monitor/index-comparison/{symbol}` 只读访问上证指数、沪深300、中证1000、科创50和创业板指。沿用行情查看权限、已授权的 TuShare `index_daily` 与 `cn_index_daily_bars` 绑定，截止日取账本末日和已收盘行情截止日的较早者。展示用价格指数不参与策略决策、绩效入账或冻结回测验收。原账本自带上证基准时优先沿用该序列。

WealthQuant 的 `api.index_net_values` 用区间首日昨收归一，计入首日涨跌。起始日没有行情或昨收无效时，按首个有效收盘起算并显示日期。前端按账本交易日对齐，净值以 1 为基准，累计收益率以 0 为基准。缺失不补值，切换到回撤或金额时不叠加指数。

### 跨工程验收

Git 保留代码、名称表、测试样例、验收基准和[受管输入摘要](../../strategies/inputs.sha256)。行情、模型和回放原包保留在受管存储中。新检出时按清单中的相对路径装配获授权的输入，在仓库根目录运行 `shasum -a 256 -c strategies/inputs.sha256` 核对完整资料。清单涵盖历史系列，仅核验上线红利时可用 `grep '/dividend/inputs/' strategies/inputs.sha256 | shasum -a 256 -c -`。旧路径链接无需提交。缺失或不匹配时复核输入来源和版本，禁止用本地文件直接覆盖验收摘要。

修改共用执行规则后，在 WealthOS 根目录运行 `make strategy-verify`。使用开发环境和本机受管历史资料，按顺序执行以下检查，任一步失败即停止。

1. 清除本次核验进程的 `PYTHONPATH` 覆盖，确认开发解释器通过 editable 装配加载相邻 WealthQuant，输出源码提交、工作树摘要和契约摘要。
2. `make strategy-check` 核对名称、发布范围、模块依赖与两端策略测试。目录变更时先单独执行 `make strategy-catalog`，检查生成物差异。
3. `make dividend-audit` 逐日核对五个上线策略，将输出与 [原始基准](../../strategies/dividend/baseline.csv) 逐字节比较。遇到差异时先定位首个差异日，保留原基准。

该命令只做本地验收，不启动账户、不提交委托、不执行生产发布。运行中账户的最新状态需另行只读核对。

### 开发规则

- `api` 和 `backtests` 均位于 `wealth_quant.strategy.series`。领域层经 `app.domain.strategy_kernel` 访问决策计算。回放通过 `app.infrastructure.wealth_quant.series.replay` 在请求处理时加载，实盘启动不得导入回测引擎。
- 相同输入和规则应调用同一份计算实现。外围只做读取、校验、业务映射和持久化。核验脚本可保留独立复算逻辑，禁止作为生产兜底。
- 未取整的逐日净资产用于递推回撤。年化沿用 252 个交易日和首尾交易日间隔，单日无年化。真实基金分红待核对时保留原精度，影子和回测到账按分计。不得将模拟值写入实际账本。
- 新增策略先在量化库实现并通过不依赖应用的测试，再在应用中接入授权、上架和发布。库内失败、行情缺口或摘要不符时停止发布，禁止静默替换数据或切换策略。
- 跨仓库修改须同步更新契约、固定样本和边界测试。量化库与对应应用版本一起验收。历史 `series.api.dividend_replay` 的调用方改从 `series.backtests` 导入。

## 上线与下架

1. 在 WealthQuant 完成研究、固定输入和独立复核。历史达标不授予交易权限。未正式上线的候选不得进入 WealthOS 发布登记、页面选项、回放或定时任务。
2. 核对正式名称、费用、资金限制、周位和直接上级。运行 `make strategy-catalog` 更新页面和名称字典，运行 `make strategy-check` 验证登记和边界。
3. 运行 `make dividend-audit`，逐日核对委托、成交、资金和净资产，再与[冻结基线](../../strategies/dividend/baseline.csv)逐字节比对。差异必须查明原因。变更基线时单独留存旧版和复核依据。
4. 下架后核验旧链接、账户只读访问、停止跟踪和任务过滤。共享签名包不能按策略拆改，原始成交、确认记录与审计链不能删除。

## 历史资料

[WealthQuant 历史归档](../../../wealth-quant/var/archive/strategy-series/wealth-os-20261219/)按原路径存放旧研究。按 `manifest.json` 的系列和路径查询，历史脚本可能依赖当时的应用接口，不作为当前可执行入口。旧版 API 适配及其输入仍在本工程保留。后台只续算红利历史，不再更新其他系列。

### 红利规则变更

- 权重、周位、因子及防御仓位只在 WealthQuant 的 `api.dividend_roll` 维护。WealthOS 负责读取授权来源、核对指纹与锚点，在写入和读取时调用同一套校验。冻结周保留原仓位，后续周由量化库计算防御仓位。
- 本金门槛、参考组合、固定融资和计划版本由 `api.dividend_manual` 提供。接口和同步任务共用 `plan_version` 判断计划是否过期。融资版复用增强周目标，计划版本仍各自独立。
- 上线名单、账户切换、真实授信和人工确认由 WealthOS 控制。冻结包中包含的历史基准不自动上线。修改规则后运行 `make strategy-check` 和 `make dividend-audit`，独立复核脚本保留自己的核对逻辑。

### 代码入口与历史复核

| 需求 | 唯一入口 | 约束 |
|---|---|---|
| 策略输入异常 | `app.domain.strategy_kernel.FeedError` | 各层直接引用同一异常类型，禁止通过行情、同步或其他服务转发 |
| 策略参数与准入 | `app.domain.dividend_manual` | 从量化库获取参数。原始签名包使用 `G4_NAMES`，含融资衍生策略时使用 `G4_VARIANTS`，上线范围由 `strategy_release` 管理 |
| 实盘行情、周目标、权益核对 | [manual.py](../../apps/api/app/infrastructure/wealth_quant/series/dividend/manual.py) | 只装配当前账户决策所需的数据，不导入回测引擎 |
| 历史包、回测输入与重算 | [historical.py](../../apps/api/app/infrastructure/wealth_quant/series/dividend/historical.py) | 复核数据源、版本和输入摘要，交给量化库计算。历史查询不改写实盘状态 |
| 冻结研究逐笔核对 | `backtests.dividend_replay.audit_frozen` | 仅限离线复核，禁止向实盘、常规回测或 API 暴露旧费用规则开关 |
| 周线历史核验 | `backtests.weekly_replay.WeeklyMarket` | 只接受标准行情结构，撮合器统一核验交易区间、周位、费用和漏单情景 |

删除旧入口前同时检查业务代码、测试和审计脚本。独立验算、历史失败记录、仍需读取的签名包及真实账本属于复核依据。测试样例需覆盖真实撮合所需的日期、目标和行情。
