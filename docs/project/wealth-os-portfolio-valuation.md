# OS-P07-S06 冻结组合输入与估值

在「组合管理 → 估值与绩效」选择本人真实账户及已授权的固定日收盘价版本。页面默认显示当前已确认账本时点。确认冻结后，可回读对应的权益、现金、逐证券市值及权重，并回到期初、原账单与确认回执。后续账单或冲销改变当前版本时，已经保存的估值仍可按固定链接回读。

## 首个估值口径

| 输入 | 冻结内容 |
| --- | --- |
| 账本 | 单个 CNY 真实账户，最多 20 项非零持仓和 400 个开放批次。固定已确认期初，或最新仍生效的外部账单确认回执。核对当前现金、持仓和成本批次，保存版本、确认时点、账单摘要及账本摘要。 |
| 行情 | 显式选择授权的标准 `daily_prices` 版本，使用估值日期的原始收盘价、币种和可得时点，保存查询摘要。完整修订历史由公共按时点查询处理。其他受支持的固定版本只接收日终前已可得的行。 |
| 汇率 | CNY 对 CNY 恒等汇率 1，随估值日终一同冻结，无需外部汇率报价。外币账户、持仓或报价要求固定汇率及公共跨币种估值契约。 |
| 时间 | 估值采用北京时间当日结束时点。账本确认时间单独保存，能区分历史日终与之后的人工确认。 |

缺价、非正价、证券映射冲突、超出日终可得时间或需要跨币种汇率时，返回明确错误并保留已保存的历史估值。用户可补齐标准数据版本并重新选择。权益、市值和权重由 WealthQuant `build_portfolio_valuation` 计算；现有仓位的市场价字段和账单参考价只用于各自业务，估值独立读取固定版收盘价。

## 实现与复验

`PortfolioState.from_fixed_inputs` 接受外部固定价格版本字符串。WealthQuant 的状态及估值 `to_dict()` 生成原生 JSON，`from_dict()` 校验内容身份。WealthOS 经唯一 Gateway 读取价格并装配这个轻量调用，沿用固定数据扫描预算与授权。批量行情准备继续通过平台已有 Worker。0152 保存业务回执和原生快照，用账户、输入内容和执行环境去重。估值不更新账户、现金、持仓、批次或订单。

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_portfolio_valuation.py tests/test_portfolio_opening.py tests/test_external_facts.py \
  tests/test_fixed_data_browser.py tests/test_data_preparation.py tests/test_python_package_architecture.py)
npm run test --workspace web -- src/features/portfolio/valuation-receipt.test.tsx
```

代表性样本沿用 S05 的合成账本，以一份新固定行情版本保存期初和期末。期初总权益 119180 CNY，期末现金 117455 CNY、证券市值 22425 CNY、总权益 139880 CNY。对照直接库调用的估值身份和完整结果。若回执未生成，先核对确认版本、价格可得时点和批次身份，再使用精确版本重试。

**下一扩展轮为 OS-P07-S07 绩效与归因。** 输入为同一账户的两个固定时点回执、原账单中的外部资金流/费用与已确认流水，以及独立固定的基准数据。区间现金流调整与收益仍由 WealthQuant 公共契约确定。现有 `attribute_portfolio_change` 只受理固定持仓。该样本包含买卖和入金，S07 须先核验分段估值或支持变动持仓与外部现金流的公共契约，再启用对应归因。

## 验收记录

2026-11-25 核验 S01 至 S05 的 33 份证据。实际源码 commit 保持 `9004e7f0d8d9`，公共估值契约补齐后工作树摘要为 `0708004c67c1…`，冻结锁摘要为 `e9bd711a2a38…`。冻结开发门禁校验 107 个锁定包和 12 项源码契约，WealthQuant 公共接口及组合架构专项 5 项通过。

170 项 API 定向回归、17 项独立 PostgreSQL 专项、290 项 Web 测试通过。静态检查、OpenAPI、生产构建和仓库门禁通过。PostgreSQL 升至 0152，验证并发重复保存只留一个回执。账单冲销恢复原余额与两个成本批次，仍可读两次原生估值及对应账本版本。

Chrome 在 1440 × 900 与 390 × 844 验证加载、错误恢复、空态、键盘选择、缺价和晚到修订阻断、改选完整版本成功、重复保存、对账回链、冲销后窄屏回读与跨账号隔离。临时环境已清理。[桌面缺价](evidence/os-p07-s06/desktop-missing.png) · [桌面估值](evidence/os-p07-s06/desktop-valuation.png) · [窄屏历史估值](evidence/os-p07-s06/mobile-valuation.png)

真实券商账本、跨币种折算、非开发发布的 wheel/hash 与部署留待对应范围验收。[机器证据](wealth-os-portfolio-valuation-evidence.json) · [可由库回读的两份原生估值](evidence/os-p07-s06/runtime-evidence.json)
