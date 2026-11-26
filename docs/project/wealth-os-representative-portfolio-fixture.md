# WealthOS 可信组合代表性样本

类型：产品证据与测试 fixture
状态：当前参考 fixture
最后核验：2026-08-11
权威范围：首次设置、外部事实导入、估值、风险与对账的合成代表性输入

## 交付结论

[样本目录](../../apps/api/tests/fixtures/wealth_os/representative_portfolio/README.md)提供一个完全合成、无个人信息、`CC0-1.0` 的三币种长期组合：

- 三个账户分别使用 CNY、HKD、USD，组合基准币种为 CNY。
- 六个合成证券覆盖股票、ETF、基金和手工资产。
- 三份现有 `wealthquant-broker-history-csv-v1` 单账户账单覆盖现金、日终持仓、买卖成交、入金/出金、佣金、税、其它费用和一次公司行动实际结果。
- 九个成本批次都有 opening lot 或 external trade 来源；批次数量与期末持仓一致，成本金额逐批守恒。
- 手工资产包含独立身份、人工估值、`effective_at`、`known_at`、证据引用和人工确认，不冒充市场行情。
- 八个异常变体覆盖缺列、重复行、未知证券、时区日期错误、缺失汇率、现金不守恒、数量不守恒和部分失败。

机器契约由 `fixture-manifest.json` 固定文件集合、SHA-256、脱敏/许可声明和覆盖项；`expected-normalized.json` 固定 parser 计数、关键标准化字段、日终守恒分量及异常 finding code。期末组合按合成汇率换算为 `475875.4000 CNY`，详细公式见样本 README。

## 当前 parser 边界

现有 broker statement parser 可逐份读取三个单币种账户账单，并验证证券、时区、费用、公司行动、FX 证据和日终守恒。它有意不根据 `average_cost` 虚构税务 lot，也不提供多账户原子 onboarding 或手工资产身份/估值导入。

因此 `initial-portfolio.json` 明确标为 `REFERENCE_OS_P01_P04` 参考 fixture 契约（既有固定标记，不映射当前开发阶段）；本制品只固定可信输入和预期，不新增生产导入 route、数据库迁移或外部连接。异常样本的完整预检、部分失败和恢复证据已由[导入失败与恢复样本](wealth-os-import-failure-fixtures.md)补齐。

## 验证

```bash
python3 scripts/verify_wealth_os_representative_portfolio_fixture.py
uv run --project apps/api pytest -q \
  --noconftest apps/api/tests/test_representative_portfolio_fixture.py
```

校验器验证文件 hash、账户/币种/资产类型、敏感字段禁集、成本批次、持仓市值、分币种现金与组合 FX 换算。定向测试把现有 parser 在隔离 provider 下加载，证明三份账单无 blocking finding，八个异常按稳定错误码失败关闭；重复校验不修改 fixture。
