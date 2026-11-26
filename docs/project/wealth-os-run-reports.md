# OS-P08-S03 报告与授权导出

从运行检索或控制台打开本人已保存的固定因子评估和策略运行，选择「读取原始结果」。报告只有在保存内容通过验真、契约匹配且内容与清单摘要都与原运行一致后才显示。因子工作台的固定评估复用同一报告组件。报告读取和下载共用 `GET /api/v1/program-runs/{run_id}/result`，由平台校验本人权限、当前来源授权及制品身份，再通过现有 Gateway 的公共 reader 有界读取。响应设置 `Cache-Control: private, no-store`，原制品的单次读取上限为 32 KiB。

| 报告 | 页面 | 下载 |
| --- | --- | --- |
| 固定因子 | 固定因子、证券、样本区间、收益标签和 Dataset，配套预测有效性及分组毛收益的图表与明细。日期筛选同步作用于当前图表与明细。 | 沿用 `wealth-os.factor-evaluation-export/v1`。包含同一保存结果的完整有界记录。相关系数无量纲，周期按交易日，收益保留小数比例与复权毛收益口径，ICIR 保留原非年化口径。 |
| 固定策略 | Runner 技术状态、逻辑时间、冻结输入和环境摘要、策略与信号身份，研究信号每页最多 10 条。权重用比值，目标数量和买卖意图使用资产数量单位。 | `wealth-os.strategy-result-export/v1` 包含同一保存结果的全部有界信号、原制品及清单摘要、单位和研究用途。目标值保留原始十进制字符串。 |

下载文件采用 JSON，记录平台运行编号、数据口径和有权回读的结果。每次点击下载都会重新请求原结果，包括浏览器已经打开报告的情形。来源停用、制品损坏、摘要变化或超过读取预算时，本次下载失败。报告只接受已支持的 JSON 契约，策略说明等字段通过文本节点展示。外部 HTML 没有同源渲染、上传或提供文件的入口。

## 验证与后续

使用相邻的 editable WealthQuant 源码，核对 commit、工作树摘要及开发锁与 S02 一致。开工时 S01、S02 改动尚在 WealthOS 工作树。独立数据库重放 P03 固定归档与 P04 策略样本，复用原 Worker 产生 S03 报告输入。无头 Google Chrome 实测因子图表和明细、两个 JSON 下载、第二账号访问、真实来源停用及恢复，以及窄屏加载和 503 后键盘重试。测试数字、样本引用和截图见[验收清单](wealth-os-run-reports-evidence.json)。

定向后端测试覆盖有界回读与结果权限，前端测试覆盖导出重新授权、引用变化、拒绝非 JSON 和信号翻页。固定策略报告只呈现公开 Runner 结果。回测报告扩展、模型实验和投资复盘的统一导出按各自流程接入。容量、全量 API 与非开发 wheel/hash 另行验收。

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_program_run_results.py tests/test_factor_execution.py tests/test_strategy_runs.py \
  tests/test_python_package_architecture.py)
npm run test --workspace web -- src/features/program-runs/run-report-export.test.ts \
  src/features/program-runs/strategy-result-facts.test.tsx src/features/factors/factor-export.test.ts
```

预期只有当前有权读取且引用一致的结果会下载，表格翻页不改变目标值和证据。失败时先检查原运行的保存引用与执行身份，再核对固定来源授权及读取上限。

下一核心轮 **OS-P08-S05 性能与资源验收** 可使用本轮固定因子、策略结果与有界读取证据，加上 P02 数据预览、P04 回测明细，测量目标环境的延迟、内存和并发上限。可选 **OS-P08-S04** 等待 WealthAgent 提供可消费的版本化服务 release、能力及准入证据。
