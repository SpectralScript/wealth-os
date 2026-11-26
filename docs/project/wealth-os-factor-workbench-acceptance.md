# OS-P03-S07 因子工作台验收

## 授权下载

- 成功的固定评估回读后可点击「下载完整评估 JSON」。文件包含运行 ID、原制品引用、冻结输入、原始摘要、逐日 IC、逐日分组结果和排除日期。单次评估下载覆盖整次运行，日期切片用于浏览图表和明细。
- 可比的评估组合可点击「下载筛选结果 JSON」。文件保留两个运行 ID、Dataset 与快照身份、样本范围、标签和两份原引用，并导出点击下载时所选的指标分类和空值筛选。并列表与下载共用同一组行规则。研究判断和依据在本人筛选视图中回读。
- 每次下载都重新调用现有授权回读。对照页面上的制品和清单摘要，授权、完整性或引用发生变化会阻止下载。单份固定结果的回读预算为 32 KiB。应用在浏览器组装 JSON，并保留原值和 `null`。分组毛收益使用未计费的复权收益小数，页面显示百分比。ICIR 使用公共非年化口径。

## 样本与范围

已核对 S01–S06 的 45 项证据和 461 个归档文件。开发依赖来源是相邻 WealthQuant `0.2.0` editable 源码，commit `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，源码工作树摘要 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`，开发锁摘要 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。[机器记录](wealth-os-factor-workbench-acceptance-evidence.json)

真实样本重放 S02 的已授权 TuShare 归档。验收选择 `000001.SZ`、`000697.SZ`，区间为 2026-09-15 至 2026-09-17 左闭右开。`book_to_price` 与 `total_return_1d` 使用同一 Dataset、正向、1 个交易日复权远期收益和两组。合成黄金继续使用 S05 的 5 日标签，覆盖数值零和因子值恒定的排除日期。固定 Dataset、评估和制品回读复用原平台 Worker 和唯一 Gateway。[固定样本与下载核对](evidence/os-p03-s07/public-check.json)

`FACTOR-G01` 由 WealthQuant 补齐因子字段单位及适用范围。`book_to_price` 未声明的单位继续可见。`FACTOR-G02` 由 WealthQuant 提供固定 Dataset 双因子对齐、缺失、有效配对与相关统计的公共契约。该缺口阻断跨因子相关性及对应导出。当前工作台使用已保存的单因子诊断，策略目录轮次可独立启动。

## 验证与复跑

离线源码门禁 12 项、API 定向回归 85 项、前端测试 269 项通过。输入回读回归覆盖刚冻结的配置。Chrome 开发代理临时中断后，从同一个已构建的 Dataset 继续验收。

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_factor_execution.py tests/test_factor_comparisons.py tests/test_program_run_results.py -q)
npm run test --workspace web -- src/features/factors/factor-export.test.ts src/features/data-platform/fixed-dataset-panel.test.tsx
```

复跑时，从因子目录进入冻结输入，构建 Dataset 并发起两条评估。核对原值、IC 和分组图表，保存比较筛选并下载。预期下载正文与同一固定制品一致，比较下载与表格同源，不可比或越权时无法下载。读取失败可从原评估重试。若验真失败，先核对账号、运行、清单摘要和当前冻结配置，再查看原运行详情。[Chrome 步骤与结果](evidence/os-p03-s07/browser-report.json)

本轮验收限既有授权离线归档、二证券显式股票池、真实 1 日及合成 5 日样本。真实 5 日、完整历史 PIT、扩大股票池、费用与滑点诊断、全量 API 和非开发 wheel/hash 另行验证。

**下一轮为 OS-P04-S01 策略目录与版本。** 先核对当前公共 `Runner`、`Strategy.run(context)` 与 `strategy.catalog` 的不可变技术目录。WealthOS 定义受控策略制品登记、安装/加载、入口解析与禁用，记录代码身份、参数及归属。策略执行与回测各自留到计划中的后续轮次。
