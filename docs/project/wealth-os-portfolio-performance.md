# OS-P07-S07 固定区间绩效与归因

在「组合管理 → 估值与绩效 → 区间绩效与归因」选择本人 CNY 账户的一对固定估值、一个有权限读取的指数版本及指数代码。同一份仍生效的确认账单须连接期初与期末。页面提供两端估值及原账单回链。冲销后需选择另一段已确认区间，原估值回执仍可回读。

| 输入 | 使用口径 |
| --- | --- |
| 两端估值 | S06 原生估值快照和摘要。期初或上一确认批次须与期末账单的基线、时间及账户一致。 |
| 外部资金流 | 来自 S05 确认账单的实际入金与出金、金额、发生时间和行摘要。 |
| 成交与股息 | 使用实际成交数量、价格、已确认成交本金、佣金、税费及现金股息、预扣税。股息按账单入账日纳入金额归因。 |
| 基准 | 选定标准 `index_prices` 版本。两端均需有对应日期且在估值前可得的收盘点位，保存两个查询摘要和可得时间。 |

修正迪茨用已知时间加权外部资金流，分子是期末权益减期初权益与外部净流入，分母是期初权益加加权资金流。两端估值无法提供逐笔资金流发生时的净值，页面将结果标为修正迪茨。基准为选定指数的点位涨跌，第三项展示两个区间收益之差。 [CFA Institute 修正迪茨说明](https://www.gipsstandards.org/standards/gips-standards-for-asset-owners/)

金额归因按证券展示持仓市值变化扣除净成交本金后的价格与成交损益，另列毛股息、股息税、佣金、成交税及其他交易费用。库核对数量和金额守恒，出现无法解释的差额时拒绝计算。缺少指数点位、超出可得时间或已冲销的账单均返回可定位原因。

WealthOS 的只读请求固定两份估值 ID、账单回执、版本和源行，调用唯一 Gateway 后展示 WealthQuant 的 `evaluate_portfolio_period` 原生输出。结果按输入可重算，同一请求返回相同摘要。账本、估值回执、订单和 ProgramRun 均不需要新增写入。批量数据准备继续走平台 Worker。本轮指数版本使用固定数据已授权入口，实际行情采集不在本轮接入范围内。

## 复验

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_portfolio_performance.py tests/test_portfolio_valuation.py tests/test_external_facts.py \
  tests/test_data_preparation.py tests/test_wealth_quant_gateway.py)
npm run test --workspace web -- src/features/portfolio/performance-result.test.tsx
```

合成样本对应 2026-01-02 至 2026-01-05 两个固定时点。预期净外部流入 20000 CNY、净损益 700 CNY、修正迪茨约 0.5675%、价格指数涨跌 1%。分别核对证券损益 480 CNY 与 155 CNY、毛股息 100 CNY、股息税 20 CNY、佣金 10 CNY、成交税 4.1 CNY、其他费用 0.9 CNY。若计算被拒绝，按提示核对账单的生效状态、起止日期或基准版本。

下一轮为 **OS-P07-S08 风险解释与处置**。S08 可消费 S06 仍生效的固定持仓、现金、市值、权重及价格版本引用，并按所需风险窗口独立冻结历史价格或暴露输入。S07 的区间收益和金额归因可作为同一账户的核对证据。

## 验收记录

2026-11-25 核验 S01 至 S06 的 40 份证据。相邻 editable WealthQuant 源码 commit 为 `9004e7f0d8d9`，工作树摘要为 `3480a8538fd3…`，开发锁摘要为 `e9bd711a2a38…`。冻结源码门禁验证 107 个锁定包及 12 项兼容测试。

165 项 API 回归、19 项隔离 PostgreSQL 专项、8 项 WealthQuant 公共契约与架构测试、291 项 Web 测试通过。静态检查、OpenAPI、生产构建和仓库门禁通过。分数成交专项用已确认本金验证金额守恒。合成 CNY 样本的绩效、归因及摘要与直接调用 WealthQuant 逐项一致。冲销后拒绝重新计算原区间，两端固定估值仍可回读。

真实 Chrome 在 1440 × 900 与 390 × 844 验证可恢复空态、键盘选择、加载及禁用、缺点位和晚到修订、百分点单位、改选版本恢复、账单与估值回链、账号隔离及无横向溢出。隔离环境已清理。 [桌面基准错误](evidence/os-p07-s07/desktop-benchmark-error.png) · [桌面区间结果](evidence/os-p07-s07/desktop-performance.png) · [窄屏区间结果](evidence/os-p07-s07/mobile-performance.png)

本轮使用 S05/S06 的合成真实账本类型验收。真实券商数据及真实基准采集、跨币种、精确 TWR、XIRR、基准总回报、非开发发布制品及部署留待独立验收。 [原生区间结果](evidence/os-p07-s07/performance-result.json) · [机器证据](wealth-os-portfolio-performance-evidence.json)
