# OS-P03-S03 因子值与覆盖展示

在「量化分析 → 因子目录 → 因子详情」选择本人已有的冻结输入配置，然后查看「因子值与覆盖」。同一个配置选择器也供「固定评估」使用。查看需要对冻结配置和来源的读取权限。已保存的 Dataset 包含当前因子即可查看，标签成熟和评估成功是提交固定评估时的条件。

本轮由相邻 WealthQuant editable 源码提供公共契约。开工时对照 S02 验收清单校验了 7 项证据、212 个黄金归档文件及前置证据摘要。实际 WealthQuant 为 `0.2.0`、commit `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，工作树内容摘要 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`，开发依赖锁摘要 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。[机器记录](wealth-os-factor-values-evidence.json)

## 数据口径

- `GET /api/v1/data/input-configurations/{configuration_id}/factor-values/{factor}` 先通过冻结配置核对本人身份、来源授权和标准依赖版本，再由唯一 Gateway 校验公共 Dataset、因子定义和原冻结质量策略。已有 ProgramRun/Worker 负责 Dataset 构建与固定评估，因子值查看直接读取已持久化快照。
- 值与样本排除来自公共 `Dataset.table(include_excluded=True)`。公共因子组成项提供样本日、因子状态和该因子的可知时间，按样本日和证券对应到明细。可知时间展示为 UTC。没有可用值时保留空值与公共原因。整组样本是否合格与所选因子是否有值分别显示。
- 覆盖使用公共 `Dataset.readiness(ReadinessPolicy)` 返回的按年份、按因子覆盖，以及合格股票池的分母、可用、缺失、时点未可知和重复计数。页面显示冻结区间的这条范围内结论。源结果给出零分母时显示「无预期样本」。整组 Dataset 的阻断信息随结果保留。
- 分布点图以公开因子原值为横坐标，以证券为纵坐标。「按日期查看」以样本日为横坐标、原值为纵坐标。同位置的点可能重叠。图和明细共享筛选后的同一批行，筛选支持样本日、证券与无可用值。点图绘制每个有值观测，缺失行保留在明细。页面使用现有 ECharts，明细每页最多 10 条，整次响应至多 62 行和 64 KiB。筛选和分页是当前页面状态。
- 单位取固定因子组成项的公共字段声明。`book_to_price` 黄金样本缺少单位声明，页面显示「库未声明」。`FACTOR-G01` 仍归 WealthQuant。公共状态 `missing_or_insufficient_history` 合并缺失和历史不足，页面保留库给出的粒度。精确拆分需相应公共状态契约支持。

## 验收与下一轮

在隔离开发环境用现有 Worker 从授权 TuShare 归档重放了原 S02 Dataset，得到同一 Dataset 与公共快照。冻结范围 `[2026-09-15, 2026-09-17)` 内，`000001.SZ` 与 `000697.SZ` 共 4 条观测，公开覆盖为 4/4。向前扩一天得到另一个固定 Dataset，其公开结果为 6 条候选、4 条可用、2 条缺失。Chrome 覆盖桌面和移动、键盘筛选、无数据提示、加载与读取恢复、只读权限、以及从同一选择器切回 S02 评估。[浏览器记录](evidence/os-p03-s03/browser-report.json)

独立 Python 回读逐行核对原值、状态、可知时间、缺失原因和公开覆盖，S02 归档的 212 个文件再次通过摘要校验。[公开回读和缺失样本归档索引](evidence/os-p03-s03/public-check.json)

API 定向回归 155 项、Web 260 项通过。Ruff、mypy、ESLint、TypeScript、OpenAPI、Next.js 构建、消费清单和 CI 门禁通过。定向验证可从仓库根目录运行：

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_factor_values.py tests/test_factor_execution.py)
npm run test --workspace web -- src/features/factors/factor-values-panel.test.tsx
```

两组测试分别核对公共快照与值、覆盖及授权输入契约，以及图表和分页使用同一切片。若值或覆盖不一致，先核对实际 Dataset、公共定义和冻结策略的摘要。

本轮样本为当前重述的二证券、单月内有界数据。完整历史 PIT、超预算输入、额外因子单位、实时数据和非开发发布另行验收。

**下一轮为 OS-P03-S04 预测有效性展示。** S04 沿用 [S02 保存的公共评估结果](wealth-os-fixed-factor-evaluation.md) 中的 `summary`、`ic_series`、`excluded_sections` 及周期、方向和实际输入摘要。S03 的公开因子值、样本区间与覆盖可用于对照来源和适用范围。真实 1 日样本只有两个有效截面，公共 ICIR 为空，展示时沿用空值。5 日周期已有合成契约证据，真实样本的验证边界见 S02。
