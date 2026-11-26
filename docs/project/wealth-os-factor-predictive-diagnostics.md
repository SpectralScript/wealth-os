# OS-P03-S04 预测有效性展示

在因子详情的「固定评估」提交运行，成功保存后可直接查看「预测有效性」。历史结果可从「查看已保存评估」进入程序运行，按行上的因子、收益周期和方向选择一次运行，再点击「读取原始结果」。两个入口均使用已经验真的本人结果。程序运行列表支持按固定因子评估筛选，仍沿用本人的状态、分页和结果访问权限。

开工时复核了 S02 的 7 项证据和 212 个归档文件，以及 S03 的 6 项证据和 63 个归档文件。实际依赖相邻 WealthQuant `0.2.0` 的 editable 源码，commit 为 `5bb0d25a77b575b91a6316d698c1b6b94fd97293`，工作树摘要为 `d7c6d2268087248d9a74420c8ee04d8d52c4adc1682052837debac0131748f05`，开发锁摘要为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。开发装配门禁离线通过。[机器记录](wealth-os-factor-predictive-diagnostics-evidence.json)

## 展示口径与验真

- 摘要直接读取 S02 制品的 `summary`。IC 与 Rank IC 是截面 Pearson 与 Spearman 相关系数在有效截面上的等权均值。ICIR 与 Rank ICIR 采用对应序列的均值除以总体标准差，按库的非年化口径显示。页面沿用实际样本区间、证券、配对数、有效截面和收益标签。
- 日期筛选使用制品返回的 `ic_series` 与 `excluded_sections`。两个上下对齐的点图和明细表使用同一切片，逐点保留原值和配对数。横轴按报告日期顺序等距排列，图上没有插值或滚动估计。日期筛选不重算整次运行摘要。
- 每个摘要和序列都绑定同一次运行的收益周期及方向。原结果接收与回读同时核对点的周期、截面日期和配对数，拒绝跨期、越界日期、重复截面以及和有效截面冲突的排除记录。继续使用唯一 Gateway 和原平台 Worker，保存制品保持 `wealth-os.factor-evaluation-result/v1`。
- 公共缺失值显示为「—」，数值 0 原样显示。若已保存的有效截面值相同，页面说明公共口径下标准差为零。其它缺失原因按库已提供的字段展示。当前 `excluded_sections` 仅覆盖库报告的预处理排除，逐日未报告状态和其它逐指标空值原因需要 WealthQuant 公共契约补充。

## 验收

- S02/S03 同一真实二证券 Dataset 重放通过。 `book_to_price` 的 1 日结果有 4 个配对和 2 个有效截面，正向 IC 和 Rank IC 为 `-1`，反向为 `1`，两次 ICIR 与 Rank ICIR 均为空值。
- 独立 5 日合成样本由同一 Worker 构建并计算。摘要的 ICIR 与 Rank ICIR 均为数值 `0`，并有一条库报告的恒定截面排除原因。正向、反向及 5 日结果均逐一比对了公共 Python 计算、原制品回读和页面数据。
- 无头 Google Chrome 验证了桌面与移动、历史运行和新提交、键盘日期切片、0 与空值、只有排除日期时的提示、503 后重试以及匿名和跨账号拒绝。[Chrome 记录](evidence/os-p03-s04/browser-report.json) [原制品与公开回读](evidence/os-p03-s04/public-check.json)

126 项 API 定向回归与 262 项 Web 测试通过。静态检查、OpenAPI、Next.js 构建、消费清单及 CI 门禁通过。定向测试可从仓库根目录执行：

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_factor_execution.py tests/test_program_run_console.py)
npm run test --workspace web -- src/features/factors/factor-diagnostics.test.tsx
```

测试核验已保存结果的单周期与日期边界、本人运行筛选、0 与空值，以及点图和明细的输入。遇到结果不一致时先核对运行、制品摘要、冻结日期和收益周期。

本轮覆盖当前重述的有界二证券样本与原始相关性诊断。真实 5 日样本、滚动或年化诊断、完整历史 PIT、全量 API 套件与非开发发布另行验证。

**下一轮为 OS-P03-S05 分组收益与局限。** 沿用 S02 保存的 `group_series`、`summary.long_short_return`、单调性和各项有效截面数，以及本轮经授权的回读路径。分组收益展示沿用公共毛收益口径，明确费用、样本范围及缺失诊断。预测有效性摘要继续绑定它各自的固定运行。
