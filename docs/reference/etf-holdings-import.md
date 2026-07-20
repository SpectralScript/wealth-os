# ETF 正式持仓与 PCF 导入

类型：参考与操作手册
状态：维护中
最后核验：2026-07-20
适用范围：ETF 组合穿透、申赎篮子核验、风险预算、组合优化与绩效归因

## 为什么必须分开三种口径

WealthQuant 不把所有“ETF 成分”都称为实际持仓：

| 口径 | 含义 | 默认用途 |
| --- | --- | --- |
| `daily_portfolio_holdings` | 发行人披露的上一营业日实际组合，包含证券、现金和其他资产 | 七日内且质量合格时优先进入行业穿透 |
| `periodic_portfolio_report` | 基金季度、中期、年度或监管报表中的实际组合 | 无合格每日持仓和指数代理时，130 日内作为最后实际持仓依据 |
| `creation_redemption_basket` | PCF 申购赎回对价和现金替代安排 | 申赎运营与来源核验；永不冒充实际组合 |

美国 SEC Rule 6c-11 要求适用的透明 ETF 在每个营业日开盘前披露将用于下一次
NAV 计算的组合持仓，包括标识、描述、数量和组合权重。SEC 同时明确 custom
basket 可以不是组合持仓的代表性样本，因此组合持仓和 basket 必须分别建模：

- [SEC：ETF Rule 合规指南](https://www.sec.gov/investment/exchange-traded-funds-small-entity-compliance-guide)
- [SEC：2025 年 ETF 网站披露核验说明](https://www.sec.gov/about/divisions-offices/division-investment-management/accounting-disclosure-information/adi-2025-15-website-posting-requirements)

中国交易所 PCF 是最小申赎单位的组合证券、数量、现金替代和现金差额。深交所规则还明确，
部分跨市场 ETF 的交易所 PCF 可能只揭示虚拟现金成分，完整成分由基金公司网站发布：

- [上交所：公告申购赎回清单](https://www.sse.com.cn/assortment/fund/list/etfinfo/redemptionlist/)
- [上交所：新版 PCF 说明](https://etf.sse.com.cn/ruleguide/guide/c/5287920.shtml)
- [深交所：ETF 申购赎回清单规则](https://www.szse.cn/disclosure/notice/fund/t20120323_516271.html)
- [深交所：ETF 数据接口中的 PCF 说明](https://www.szse.cn/marketServices/technicalservice/history/P020180328468163769756.pdf)

国内基金定期报告属于正式实际组合披露，但存在明显时间滞后。系统保存其 `published_at`
并只在当时已知的历史计算中使用：

- [证监会：公开募集证券投资基金信息披露管理办法](https://www.csrc.gov.cn/csrc/c106256/c1653985/content.shtml)
- [证监会：2026 年基金定期报告内容与格式准则](https://www.csrc.gov.cn/csrc/c101954/c7619929/content.shtml)

## 数据优先级

ETF 一级行业暴露按以下顺序解析：

1. 截至目标日已公开、持仓日不超过七天且通过质量门禁的每日实际组合。
2. 同 provider、正式稳定 `index_code`、不超过 45 天的指数成分代理。
3. 截至目标日已公开、不超过 130 天且通过质量门禁的定期报告实际组合。
4. ETF 自身的直接分类；缺失时风险硬门禁失败关闭。

PCF 不参与上述实际组合选择。该顺序有意让新鲜、可验证的指数代理优先于陈旧定期报告，
同时让每日实际组合覆盖主动 ETF、抽样复制、现金和成分偏离。

## 导入前准备

1. 在“数据中心 → 数据源 → ETF 正式披露”中保存并测试数据源。
2. 从发行人、基金管理人、交易所或监管机构获取原始文件。
3. 记录原始 HTTPS 地址、公告编号/发行人文件名/SEC accession、持仓日期和实际公开时间。
4. 将原文件转换为 UTF-8 CSV；转换过程不得修改经济含义。
5. 确保 ETF 与所有证券成分已存在于永久证券主数据。

## CSV 契约

文件必须包含以下列；不适用的值保留空白，不能删除列：

| 列 | 说明 |
| --- | --- |
| `component_type` | `security`、`fund`、`cash`、`derivative` 或 `other` |
| `identifier_type` | `instrument_id`、`ticker`、`isin`、`cusip`、`sedol` 或 `figi` |
| `identifier_value` | 证券永久标识；非证券资产可空 |
| `market_code` | `ticker` 对应的 WealthQuant 市场代码，例如 `CN`、`US` |
| `holding_name` | 原始披露名称 |
| `quantity` | 证券数量；PCF 的证券/基金成分必填 |
| `weight` | 小数权重，`1` 表示 100%；实际组合每行必填 |
| `market_value` | 原始披露市值，可空 |
| `currency` | ISO 4217 币种，可空 |
| `source_record_id` | 文件内稳定且唯一的来源记录 ID |
| `cash_substitution_flag` | PCF 现金替代标志，可空 |
| `creation_cash_amount` | PCF 申购替代金额，可空 |
| `redemption_cash_amount` | PCF 赎回替代金额，可空 |

示例：

```csv
component_type,identifier_type,identifier_value,market_code,holding_name,quantity,weight,market_value,currency,source_record_id,cash_substitution_flag,creation_cash_amount,redemption_cash_amount
security,ticker,600000.SH,CN,浦发银行,600,0.60,600000,CNY,row-001,,,
security,ticker,600001.SH,CN,示例科技,400,0.40,400000,CNY,row-002,,,
```

## 质量门禁

- 文件最多 10 MiB、5,000 行，列名和 `source_record_id` 必须唯一。
- 证券与基金成分必须唯一解析到永久证券身份；系统不按名称模糊匹配。
- 实际组合每行必须有权重，权重合计需处于 99.5% 至 100.5%。
- 正权重中可解析为股票证券的权重至少为 99.5%。
- 导入成功不等于获准穿透：权重或身份覆盖不足时仍保存标准化证据，但
  `lookthrough_eligible=false`。
- PCF 无论权重多完整，`lookthrough_eligible` 始终为 `false`。
- 任一结构或身份错误导致整批拒绝，不写入任何成分。

风险穿透时还会按所选行业体系重新检查成分行业覆盖率至少为 99.5%；缺失行业分类会失败关闭。

## 幂等、时点与审计

- 幂等键为 ETF 永久身份、来源类型、`as_of` 和文件 SHA-256。
- `published_at` 是 point-in-time 知识边界；历史目标日早于公开时间时不能使用该快照。
- 数据库保存标准化快照、成分、文件哈希、来源地址、来源文档 ID、质量发现和操作人。
- 原始 CSV 内容不持久化，也不通过列表 API 返回。
- 目标组合、优化运行和风险证据会冻结快照 ID、成分记录 ID、分类记录 ID、覆盖率与来源摘要。

## 当前自动化边界

当前已完成正式文件受控导入、质量门禁、实际持仓优先级和 DataHub 工作台。发行人网站、
上交所/深交所 PCF、SEC N-PORT 的自动下载和多格式解析仍应作为独立 adapter 开发：

- adapter 只能写入本契约，不得绕过导入校验和永久证券身份。
- 每个来源需固定官方 endpoint、频率、授权/使用条款、原始哈希和解析版本。
- HTML 页面抓取不能作为唯一生产路径；优先使用交易所文件、发行人 CSV/XML 和监管结构化申报。
