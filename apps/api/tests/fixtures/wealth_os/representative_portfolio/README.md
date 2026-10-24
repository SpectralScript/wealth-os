# WealthOS 可信组合代表性样本

状态：当前参考 fixture
样本版本：`wealth-os-representative-portfolio-v1`
数据性质：完全合成、无个人信息
许可：`CC0-1.0`

## 用途与边界

本目录为首次设置、历史外部事实导入、估值、风险、对账和后续页面状态提供稳定输入。所有名称、账户 ID、证券 ID、交易 ID、金额和时间均为测试设计，不来源于任何个人、券商账户或真实账单；`SAMPLE-*` 证券也不是投资建议。

三份 `statements/*.csv` 使用现有 `wealthquant-broker-history-csv-v1` 契约，可由 `broker_statement_imports._parse_statement` 解析。`initial-portfolio.json` 是可信组合首次设置的参考 fixture 契约，用于补充当前单账户账单 parser 不应推断的成本批次、手工资产身份和人工估值事实。本样本不包含券商登录、凭证、实时连接或外部写入能力。

实现轮次见[开发计划](../../../../../../docs/project/wealth-os-development-plan.md)。`REFERENCE_OS_P01_P04` 是既有 fixture 的固定标记，不映射当前开发阶段。

## 覆盖内容

- 一个 CNY 基准组合，三个合成账户分别使用 CNY、HKD、USD。
- 股票、ETF、基金和手工资产六个合成证券身份。
- 现金、完整日终持仓、九个明确来源的成本批次、买卖成交、佣金、税、其它费用、入金、出金和一次现金分红实际结果。
- 一条带 `effective_at`、`known_at`、证据引用和人工确认的手工估值外部事实。
- 七条带日期的合成 FX rate，为 HKD/USD 同时提供前值和当前值，并把各账户期末价值归一到 CNY；不能作为真实市场汇率使用。
- 八个异常样本覆盖缺列、重复行、未知证券、时区日期错误、缺失汇率、现金不守恒、数量不守恒和部分失败。

## 字段说明

`initial-portfolio.json`：

- `accounts[].statement` 指向该账户的单币种历史账单；`ending_cash` 是守恒后的期末现金。
- `instruments[].identity_source` 区分合成主数据和人工外部事实身份。
- `ending_positions` 是 2026-01-05 的标准化数量、价格和市值。
- `lots` 只记录有明确来源的 opening lot 或成交 lot；`remaining_cost_basis = remaining_quantity × unit_cost`。
- `manual_external_fact` 保留事实生效时间、系统知悉时间、证据和人工确认，不把估值伪装成市场行情。
- `expected_totals` 按账户原币记录，并使用 `fx_rates_to_cny` 得到组合基准币总额。

CSV 字段和业务规则以[券商账单导入契约](../../../../../../docs/reference/broker-statement-import.md)为准。`expected-normalized.json` 固定 parser 计数、关键标准化字段、守恒分量和异常 finding code；完整文件 hash 位于 `fixture-manifest.json`。

## 金额与数量守恒

```text
CNY 现金：100000 - 3025 + 400 + 20000 + 80 = 117455
HKD 现金： 50000 - 3085 - 5000             = 41915
USD 现金： 20000 + 1023 - 505              = 20518

CNY 股票：10 + 2 = 12；ETF：1000 - 100 = 900
HKD 股票：100 + 10 = 110
USD 股票：20 - 5 = 15；基金：30 + 2 = 32；手工资产：1
```

期末账户总额：

| 币种 | 现金 | 持仓市值 | 原币总额 | CNY 汇率 | CNY 等值 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CNY | 117455.0000 | 21885.0000 | 139340.0000 | 1.00000000 | 139340.0000 |
| HKD | 41915.0000 | 34100.0000 | 76015.0000 | 0.92000000 | 69933.8000 |
| USD | 20518.0000 | 16510.0000 | 37028.0000 | 7.20000000 | 266601.6000 |
| 合计 |  |  |  |  | 475875.4000 |

## 使用和更新

```bash
python3 scripts/verify_wealth_os_representative_portfolio_fixture.py
uv run --project apps/api pytest -q \
  --noconftest apps/api/tests/test_representative_portfolio_fixture.py
```

修改任何 fixture 后必须同步标准化预期和 hash；校验器不得自动改写文件。若未来首次组合 parser 落地，应消费 `initial-portfolio.json` 并保留现有账单 parser 对“不虚构 lot”的边界。
