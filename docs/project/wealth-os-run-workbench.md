# OS-P08-S01 运行工作台

2026-11-25 · 源码开发验收通过。首页 `/home` 汇总本人核心运行的健康、结果、失败和计划异常。用户可从摘要进入原控制台、因子目录、策略目录、固定运行计划和系统诊断。[机器验收清单](wealth-os-run-workbench-evidence.json)

## 首页读取范围

| 区域 | 来源及读取边界 |
| --- | --- |
| 运行健康 | 复用平台健康检查。排队、运行与重试的数量来自本人最近 20 条运行中的核心操作，显示采样范围。 |
| 因子和策略结果 | 分别读取最多 20 条本人成功的固定因子评估、策略执行或固定回测，投影其中有保存引用且仍满足原来源授权的最新记录。省略结果原文、冻结输入和存储位置。 |
| 近期失败运行 | 同一批运行中最多展示 3 条核心失败。链接定位原运行，原控制台负责错误详情及恢复动作。 |
| 周期异常 | 查询首批最多 4 份本人启用计划，每份复用最近 20 次触发的异常通知，首页展示最多 4 条。计划链接按固定 ID 回读并打开原通知，用户可继续定位触发或查看全部计划。 |

`GET /api/v1/program-runs` 提供可选的 `readable_results` 条件。结果分页沿用原游标，在同一有界窗口复用详情的来源权限检查。遇到已撤权记录时保留继续分页的游标。原控制台负责验证文件完整性和读取原生结果。计划新增按 ID 的本人读接口，列表可按启用状态和限制读取。首页独立显示各数据源的加载、空态和错误，核心工作台只聚合已接入的核心运行类型。

WealthOS 复用唯一 Gateway、ProgramRun 和平台 Worker，保存量化原生结果的原引用。工作台只读，不引入持久化待办或第二套运行状态。

## 复验

核对 P01、P03、P04、P06 与 P07 的 6 份清单和 107 个证据文件。开发装配使用干净的相邻 WealthQuant `076989e3343e639e9254438b731ea90c616749f4` 工作树，源码摘要与 P07 验收一致。沿用 P03 固定数据归档和 P04 已归档策略，同一平台 Worker 完成数据准备、Dataset 物化、因子评估与策略执行。以受控时点调用原调度器生成错过通知。两组账号均无真实组合。PostgreSQL、原生制品引用和容器回收已核验。

Chrome 使用 1440×900 与 390×844，验证键盘回到因子及策略原运行、周期异常定位并聚焦触发、其他账号的空态和越权拒绝、单项 503 后重试及无横向溢出。[桌面工作台](evidence/os-p08-s01/desktop-workbench.png) [窄屏恢复](evidence/os-p08-s01/mobile-recovered.png) [浏览器记录](evidence/os-p08-s01/chrome.json)

在仓库根目录执行定向复验。预期撤权结果退出摘要、原运行历史仍能按游标查阅、计划只向本人可见、失败区域独立恢复。若失败，先核对运行来源授权、计划是否启用以及各接口的实际返回。

```bash
./scripts/wealth-os-ci development
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_program_run_console.py tests/test_automation_plans.py tests/test_automation_scheduler.py)
npm run test --workspace web -- src/features/run-workbench/run-workbench.test.tsx
```

本轮实际 Worker 样本覆盖固定因子和策略执行，固定回测在 Chrome 覆盖空态入口。跨模块待办、检索和失败处置流程由 S02 交付。规模、目标部署和非开发 wheel/hash 分别在性能与部署轮次验收。连续模拟仍由 WealthQuant 公共契约缺口 SIM-G01 约束。

## S02 输入

复用本人 ProgramRun 及原详情权限、`readable_results` 有界索引、计划 ID、异常通知及触发 ID。用户应能检索到本人一条失败运行，回到原控制台完成处理。启用范围从核心运行、周期通知与保存结果开始。
