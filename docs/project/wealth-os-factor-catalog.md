# OS-P03-S01 因子目录与详情

从「量化分析 → 因子目录」进入 `/quant/factors`，可按名称、定义和自动评估能力筛选。`/quant/factors/[name]` 可直接打开因子定义，显示版本、固定计算参数、原生依赖频率、时点滞后、输出字段、单位、窗口、日历及定义声明的假设和限制。

两个读取入口为 `GET /api/v1/quant/factors` 和 `GET /api/v1/quant/factors/{name}`。已登录账号可读取公共元数据。接口通过唯一 QuantGateway 使用 `Workspace.factors.availability()`、具名因子定义及 `Workspace.features.schema()/dependencies()`。轻量读取使用短生命周期 Workspace，无需本人数据目录、来源凭证、行情读取或计算任务。WealthOS 负责授权与显示，因子算法、定义和单位仍归 WealthQuant。平台 Worker 沿用既有执行链。

## 公共口径与验收输入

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
