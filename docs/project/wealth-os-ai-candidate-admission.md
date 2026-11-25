# OS-P08-S04 可选 AI 候选闭环准入复核

2026-11-25，AI 候选闭环等待 WealthAgent release。已交付关闭态和进程边界回归，核心轮次可继续。

## 前置和实物

已复核 S03 报告、S02 运行待办和 P04 策略验收证据。WealthQuant 继续从相邻 editable 工作树加载。实际 commit 为 `076989e3343e639e9254438b731ea90c616749f4`，工作树干净，源码摘要和开发锁均与 S03 一致。WealthOS 开工时已有尚未提交的 S01 至 S03 改动。所有身份与摘要见[验收清单](wealth-os-ai-candidate-admission-evidence.json)。

| 前置 | 已发现实物与缺口 | 责任 |
| --- | --- | --- |
| 独立发布与兼容 | 相邻 WealthAgent 当前位于无提交的 `main`。本地备有 `0.1.0a1` wheel、源分发包和容器镜像，协议快照为 `v1alpha1`。未发现能绑定这些实物的 release manifest、兼容与 conformance 证据。 | WealthAgent 的 WA-P05 独立交付可启动服务、确定的发布身份、版本化协议及准入证据。 |
| 固定策略解释 | 当前 `POST /v1/runs` 接收自由文本、可选引用及回合上限。响应包含自由文本、引用和工具回执。现有快照未定义固定策略解释的结构化结果、用量回执和已授权上下文的执行边界。 | WealthAgent 的 WA-P02 提供可消费的结构化能力、用量与隐私执行证据。引用与主张按 WA-P03 的公开能力复验。 |
| 候选及人工处置 | 关闭态只展示当前页面范围。WealthOS 现有授权 reader 可以读取 S03 的固定策略结果及内容摘要。 | WealthOS 在实际服务准入后登记 AIRequest，复核引用、预算和隐私，校验候选并保存人工处置。 |

本轮只读取公开协议、计划和构建身份。AI 抽屉明确显示关闭状态，只有退出操作。服务调用仍遵循独立进程边界，新增架构测试扫描 WealthOS API 与 Worker 生产模块中的 `wealth_agent` 静态导入。

## 关闭态验收

在独立 PostgreSQL、Redis 和 Celery 环境中，以固定 Dataset 与本人策略申请重放原策略执行流程。Chrome 从策略申请打开 AI 抽屉并用键盘关闭，随后通过原入口新建运行。平台 Worker 通过唯一 Gateway 执行成功，原控制台验真同一结果并完成 JSON 下载。窄屏复验抽屉、键盘焦点与报告回读。浏览器验收未发出 Agent 或外部服务请求。自动化检查与 Chrome 证据见[验收清单](wealth-os-ai-candidate-admission-evidence.json)。

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest -q \
  tests/test_python_package_architecture.py tests/test_strategy_runs.py tests/test_program_run_results.py)
npm run test --workspace web -- src/components/layout/main-shell.test.tsx
```

预期是独立进程边界通过、关闭态无输入或提交控件、退出归还焦点。失败时核对新增依赖和导入位置，复验 AI 抽屉的操作与原策略控制台。

## 恢复 S04 的输入

用独立 release 及其服务身份和兼容性证据，选择 S03 中一条本人有权查看的固定策略运行。冻结用途、ProgramRun 编号、制品与清单摘要、最小字段范围、预算和截止时间。用官方协议样本同时验证正常解释、无效引用、交叉账号、费用或时间上限、失败降级与来源撤权。WealthOS 只把经过授权和校验的结果登记为候选，人工接受后才允许生成关联该固定策略结果的解释草稿，并保留拒绝及审计记录。

真实 Agent 请求、预算执行、隐私校验、候选与人工处置仍未验收。非开发环境的 WealthQuant wheel/hash 单独验收。**下一核心轮为 OS-P08-S05 性能与资源验收**。
