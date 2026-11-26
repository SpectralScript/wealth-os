# OS-P07-S08 固定组合风险与人工处置

从「组合管理 → 估值与绩效」的固定估值回执进入「解释此估值风险」，或打开「风险管理 → 暴露与情景」。选择当前账本的 S06 估值、相同交易所的固定日历和固定日行情，登记单证券权重与年化波动率上限。可在「风险例外」回读已登记风险及其处置。

| 输入或输出 | 契约 |
| --- | --- |
| 估值暴露 | 原生 S06 持仓权重、现金权重、市值及估值内容摘要。 |
| 固定历史 | 单个 CNY 账户和交易所。最近 21 个开市日收盘价产生 20 个日收益样本，窗口末值必须与固定估值相等。日历和价格均须有固定版本、查询摘要和可得截止时间。 |
| 技术结果 | WealthQuant 用原始收盘价计算简单价格收益，复用默认向对角阵收缩的日协方差估计。现金按零波动处理，使用 252 日年化。原 `risk.calculate` ProgramRun 及平台 Worker 返回日方差、年化波动率、正态 95% VaR/预期损失、含现金集中度及方差贡献。 |
| 业务阈值 | 比较单证券权重与年化波动率的两项明确上限。现金暴露可见，单证券权重上限适用于非现金证券。 |
| 人工例外 | 本人账户的管理员可针对当前仍有效且已计算的超限结果说明理由，批准 1 至 30 天。到期或账本失效后自动停止生效。 |

历史缺行、空价格、迟到版本及窗口末值不一致时保留已知暴露，计算覆盖为 `partial`，业务状态为 `blocked`，技术数值为空。等待 Worker 或执行失败时也阻断处置。可从风险记录回链固定估值与平台运行，修复数据后选用新固定版本。旧风险结果可历史回读，已经冲销或被更新的账本不能继续批准例外。

0153 只保存业务风险记录、冻结阈值、固定证据引用、既有 ProgramRun 及追加式例外。技术值从原运行有界投影读取，无第二套 ORM 量化结果库。人工处置与超限项各自保留，即使例外有效也能查看原值、运行记录及结果摘要。批准没有订单、仓位或投资决定副作用。

## 复验

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_portfolio_risk.py tests/test_program_run_execution.py tests/test_wealth_quant_gateway.py \
  tests/test_portfolio_valuation.py tests/test_external_facts.py)
npm run test --workspace web -- src/features/risk/portfolio-risk-result.test.tsx
```

预期同一冻结估值与固定日历、价格版本及阈值重复提交只登记一份业务记录和一个运行。缺一笔证券报价或一日日历时不得派发。运行完成后对照独立 WealthQuant 调用的协方差和风险值。超过阈值时人工例外只更新业务处置，技术摘要、超限项和权重保持原值。

下一轮为 **OS-P07-S09 调整建议**。可消费已核验的 S06 估值、S08 的风险运行、输入版本、阈值与仍有效的业务处置，再独立接入 WealthQuant 优化及目标组合公共契约。

## 验收记录

2026-11-25 复核 S01 至 S07 的 48 份证据。相邻 WealthQuant editable 源码 commit 为 `9004e7f0d8d9`，本轮工作树摘要为 `0b998067ea98…`，开发锁摘要为 `e9bd711a2a38…`。冻结源码门禁核验 107 个锁定包和 12 项源码兼容测试。

159 项 API 回归、20 项隔离 PostgreSQL 专项、5 项 WealthQuant 契约测试和 293 项 Web 测试通过。静态、OpenAPI、生产构建和仓库门禁通过。隔离 PostgreSQL 升至 0153。真实 Celery Worker 接收固定风险 ProgramRun，经无网络沙箱返回与直接调用 WealthQuant 一致的原值，沙箱已回收。

沿用 S05/S06 的合成 CNY 账户。风险窗口从 2025-12-08 至 2026-01-05，包含 21 个收盘点。样本年化波动率为 2.7996%，一项证券权重 13.2971% 超过登记的 10% 上限。限期例外生效后，原技术摘要及超限项保留。期末账单冲销后，历史风险值可读，例外处置阻断。 [原技术运行](evidence/os-p07-s08/risk-run.json) · [业务处置与技术结果](evidence/os-p07-s08/risk-result.json)

Chrome 在 1440 × 900 和 390 × 844 验证空态、键盘选择、缺行情阻断、完整版本恢复、Worker 状态变化、超限与例外、窄屏回链以及跨账号隔离。临时 PostgreSQL、Redis 和服务已清理。 [桌面缺行情](evidence/os-p07-s08/desktop-partial-risk.png) · [桌面超限](evidence/os-p07-s08/desktop-completed-risk.png) · [窄屏例外](evidence/os-p07-s08/mobile-risk-exception.png)

真实券商账本及历史行情、多交易所、跨币种、复权收益、因子、行业、流动性及压力情景留待对应范围。非开发发布的 wheel/hash 与部署另验。 [机器证据](wealth-os-portfolio-risk-evidence.json)
