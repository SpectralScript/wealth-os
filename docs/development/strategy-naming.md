# 策略命名规范

查阅[上架名称对照表](../../strategies/names.md)和[策略谱系](../../strategies/README.md)。开发分工见[策略代码与数据分工](strategy-series.md)。

## 名称与身份

| 字段 | 维护方 | 含义 | 示例 |
|---|---|---|---|
| `internal_code` | WealthQuant | 跨工程唯一、永久保留的内部代码 | DIV-G4-C |
| `internal_series_name` | WealthQuant | 同源策略共享的投资范围和核心机制 | 红利月榜动态股债配置 |
| `internal_name` | WealthQuant | 区别同系列版本的信号、权重、期限或约束 | 五股核心复核占股票预算80% |
| `formal_series_name` | WealthOS | 用户可理解的投资对象与组合方式 | 红利股债配置 |
| `formal_name` | WealthOS | 用户选择版本时最需要辨认的规则 | 五股核心复选 |

1. 新内部代码用大写字母开头，后续用大写字母、数字和连字符分段。沿用可识别的系列和分支前缀，新增变体使用独立后缀。禁止重用已退役代码、嵌入收益排名或使用“最新版”。上下级由 `parent` 明确登记，不能拆解字符串推断。
2. 运行键 `code` 与内部代码分开。新增版本优先使两者一致。历史运行键保留原拼写和大小写，如 `N稳` 对应 `RES-C1`，`DDR-Half-R1` 对应 `DDR-HALF-R1`。账户、请求、链接、审计、回测和指纹继续使用原键。名称和别名仅用于阅读与检索。
3. 系列按共同机制划分，分支描述现金、融资、信号来源或执行差异。名称在同系列内唯一。数字须指明实际含义，月榜前16指候选范围，均不表示组合总持股数。融资版本的正式名称必须包含“融资”。避免“稳健”“优选”“进取”等缺少判别依据的词，不作收益承诺。
4. 只有已上架版本拥有两项正式名称。界面按“正式系列名称 · 正式名称”显示，涉及账户选择时保留运行键。研究和退役版本的内部名称由 WealthQuant 维护，旧快照原文保留。无法识别的历史键显示快照原名或键本身。正式名称、别名、父版和研究结论均不授予上架或交易权限。

## 实施与验收

- 新增或派生版本时，在 [Quant 内部名称表](../../../wealth-quant/src/wealth_quant/strategy/series/naming.py) 和 [谱系](../../../wealth-quant/src/wealth_quant/strategy/series/catalog.py) 同步登记。固定研究专题见 [研究名称表](../../../wealth-quant/src/wealth_quant/strategy/series/research_names.py)。临时共振候选使用自身代码和名称，继承来源系列。
- 上架时在 [OS 发布登记](../../apps/api/app/domain/strategy_release.py) 只填写 `FORMAL_NAMES`，发布集合和登记表自动生成。下架时移除对应条目和已生成的策略详情页，保留历史关联与旧名。改展示名不改键，旧名保留在检索别名中。规则、执行或风险边界发生实质变化时新建版本并重走准入流程。
- 运行 `make strategy-catalog` 生成目录和 Web 名称字典。禁止手工改生成物。运行 `make strategy-check` 核对版本覆盖、代码和名称唯一性、上架范围及生成物同步。界面变更另测回放选择、实盘范围、旧链接、旧名检索和归档展示。
