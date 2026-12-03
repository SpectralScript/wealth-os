# OS-P03-S01 因子目录与详情

从「量化验证 → 因子目录」进入 `/quant/factors`。同一列表支持按大类、F01–F23 类别、业务代码、计算标识、公式和状态筛选。分类计数包含普通计算、固定截面和缺少依赖的目录条目。尚无计算定义的类别仍可浏览，已有研究卡片时提供对应入口。

`/quant/factors/[name]` 可直接打开因子定义，显示所属分类、版本、固定计算参数、原生依赖频率、时点滞后、输出字段、单位、窗口、日历及定义声明的假设和限制。从详情返回目录时打开该定义所属的类别。

两个读取入口为 `GET /api/v1/quant/factors` 和 `GET /api/v1/quant/factors/{name}`。已登录账号可读取公共元数据。接口通过唯一 QuantGateway 消费 Wealth Quant 的 `public_factor_catalog()`、`public_factor_entry()` 和 `Workspace.factors.availability()`。相同公共记录为目录和详情提供中英文业务标识、口径、输出字段和标准数据绑定。评估状态来自工作区的能力声明。轻量读取使用短生命周期 Workspace，无需本人数据目录、来源凭证、行情读取或计算任务。WealthOS 负责授权与显示，因子算法、定义和单位仍归 WealthQuant。平台 Worker 沿用既有执行链。

当前分类和业务口径由 WealthQuant 公共 Python API 提供。目录读取 `entries`，一个公共定义对应一行，业务代码和口径随行返回。详情返回同一业务口径。

`/quant/factors?category=F08` 展示规模与公司结构因子。目录和详情沿用同一组研究用途标签，可以用「预测研究」「风险暴露」「样本分层」搜索。缺少完整历史国有持股资料的 `STATE_OWN` 仍可按业务代码查找。

`/quant/factors?category=F09` 汇集多个交易日窗口的动量、均线、回归趋势及突破因子。
按 `LOG_SLOPE`、`TREND_R2` 或 `TREND_QUALITY` 可定位代表周期，其他周期保留各自的计算标识。

`/quant/factors?category=F10` 汇集反转、回撤、历史价格位置和超跌状态。按 `HIGH52_DIST` 可查找 364 个自然日的高点距离，按 `REBOUND_SIZE` 和 `RECOVERY_RATIO` 可查看谷底确认条件及公式。

`/quant/factors?category=F11` 展示波动率、Beta、真实波幅、极端收益和尾部风险。详情给出日频或年化口径、使用的标准数据和固定输入要求。ATR 和 NATR 须绑定已核验的停牌版本。市场 Beta、下行 Beta 和特异性波动率须先在 WealthQuant 以明确的基准构建固定 Dataset，再将 Dataset 及其精确 `index_prices` 版本登记到受管准备组。系统验证指数版本中的证券与该 Dataset 实际使用的基准一致。

`/quant/factors?category=F12` 分别展示成交股数、人民币成交额、普通换手率和流动性风险。价格冲击 `PRICE_IMPACT` 使用已有标准资金流向，扩展准备组可绑定精确的 `money_flows` 版本。零成交比例 `ZERO_TRADE` 使用量额和核验停牌证据，须绑定精确的 `suspensions` 版本。买卖价差 `BIDASK_SPREAD` 在目录显示「缺少依赖数据」，说明所需历史的同一时点双边报价。

`/quant/factors?category=F13` 展示量价相关、方向成交量、资金流、突破和背离。按 `VWAP_BIAS` 可查看基于未复权日成交额和股数的成交均价偏离。按 `OBV` 或 `VPT` 可查看累积定义，复算时沿用冻结行情计划的起始日。放量突破和缩量回撤的基础分量可在 F09、F10、F12 目录独立查看。

`/quant/factors?category=F02` 将 `ROE`、`CORE_PROFIT` 等业务标识和已有盈利质量定义放在同一个列表。打开详情可查看标准数据依赖，并选择含该因子的固定 Dataset 验证数值。具体证券和时期的可用值取决于该 Dataset 的财报覆盖与历史证据。

报告期因子可在 WealthQuant 自动评估。每个决策日只使用当天可知的公告和修订，未来收益按选择的交易日期限计算。WealthOS 的「固定评估」使用已保存且同时含该因子和收益标签的 Dataset。

财报金额由固定原始版本转换为标准数据。配置可选择已经接入固定来源的财报与停牌因子，构建前须核验全部精确版本和来源授权。默认财报金额口径要求有历史可用日证据。目录显示的是计算和输入能力，特定证券的覆盖和收益是否成熟取决于所选版本和日期。

## OS-P03-S01 公共口径与验收输入

- 前置为 [P02 验收机器记录](wealth-os-p02-acceptance-evidence.json)，开工时复核了其中 38 项证据及 404 个归档文件。
- WealthQuant 使用相邻 editable 源码 `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，工作树摘要为 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`，开发锁摘要为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。具体依赖与源码环境见[本轮机器证据](wealth-os-factor-catalog-evidence.json)。
- 实测公共目录有 173 项定义，其中 133 项支持自动日频评估，40 项保留公共受限原因。数量随源码变化。自动评估能力说明来自默认公共来源声明，特定证券、期间、权限和固定 Dataset 仍需单独核验。
- `book_to_price` 是正向目录探针。它公开了市净率倒数定义、`price_to_book` 依赖、`daily_indicators`、日频和一个交易日观察滞后。其输出单位在公共 Schema 中未声明。受限探针 `announced_holder_contraction` 保留缺少标准输入装配规则的原因。

## 检查与下一轮

- 定向 API 测试从 `apps/api` 运行 `../../infra/quant-development/.venv/bin/python -m pytest -q tests/test_factor_catalog.py tests/test_wealth_quant_gateway.py tests/test_python_package_architecture.py tests/test_openapi_schema_manifest.py tests/test_openapi_typescript_generation.py`。重点核对真实定义、Schema、依赖、单位、匿名拒绝、未知因子与依赖错误。若只读路径触发凭证、取数或计算，视为验收失败。
- 43 项定向 API 测试通过。使用 `npm run test --workspace web` 运行的 259 项 Web 测试全部通过。Ruff、mypy、Web lint、生产构建、OpenAPI 和仓库策略门禁通过。Web 测试失败时按目录查询、详情绑定和恢复动作定位对应断言。[机器证据](wealth-os-factor-catalog-evidence.json)
- Chrome 验收采用用户已许可的无头 Google Chrome，以 1440×900、390×844 查看真实 API、身份匹配、详情深链、键盘、权限及错误重试。模拟的 503 用于前端恢复测试，服务端 503 映射另有定向测试。[浏览器记录](evidence/os-p03-s01/browser-report.json)
- `FACTOR-G01` 归 WealthQuant。公共输出 Schema 尚缺部分单位及逐因子的完整适用范围。目录显示已声明事实。S03 至 S05 开始展示特定指标、图表和导出前须核对对应单位和适用范围，S07 验收该边界。
- 下一轮为 **OS-P03-S02 发起固定评估**。输入包括本轮公共定义与摘要、P02 精确 Dataset 和授权引用、同一个平台 Worker，以及能验证跨证券截面和成熟标签的黄金样本。P02 单证券 Dataset 可作为固定来源及引用验证样本。S02 需选择并验收一种既有公共评估入口，解决 `INPUT-G03` 的固定输入桥接和技术结果保存/回读，拒绝来源不一致。S01 提供目录与定义回读。

完整 PIT、真实来源联网采集和非开发发布沿用独立验收。
