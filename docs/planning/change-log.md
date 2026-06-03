# 开发记录

更新时间：2026-06-03

本文件记录分支、阶段成果和验证基线。它替代旧的逐步实施计划目录，作为“发生过什么”的统一入口。

## 记录规则

- 只记录已经完成或正在收口的事实，不写未确认的设想。
- 每次重要提交、切片验证或里程碑切换后更新本文件。
- 验证记录必须包含命令、结果和残余风险。
- 详细设计写入对应设计文档或运行手册，不在这里展开。

## 当前分支记录

- 分支：`codex/usability-optimization`
- 主题：DataHub 可用性优化、数据源管理档案化、原始接口能力和通用数据项落库。
- 最新本地状态：相对 `origin/codex/usability-optimization` 本地领先。
- 最近提交主题：
  - `feat(data): 扩展数据源原始接口支持`
  - `feat(data): 重构数据源管理前端体验`
  - `docs(data): 记录数据源管理彻底重设计方案`
  - `refactor(data): 深度重构数据源管理前端`

## 阶段记录

### V0 基础框架

V0 覆盖 M0-M12，已完成并形成 `v0.13.0` 小资金实盘准备态。完成范围包括工程基础、认证、市场主数据、行情、自选股、新闻、策略、回测、组合风控、订单模拟、生产部署、复盘归因和券商安全门。

### V1-M1 DataHub 基础

完成内容：

- 新增 DataHub provider、job、quality issue 和 lineage 基础模型。
- 新增 `/api/v1/data/*` 基础 API。
- 新增前端 `/data` 数据中心。
- 清理前端固定样本行情和固定默认证券。

### V1-M2 A 股真实数据入口

完成内容：

- 新增 TuShare fixture normalizer 和真实 fetch contract。
- 新增 AKShare supplemental 日 K normalizer。
- 新增日 K DataJob 执行器和质量规则。
- 新增 A 股复权因子、基础财务模型和迁移。
- 股票画像和自选股展示数据新鲜度与开放质量问题。
- 新增 A 股日 K 手动同步入口。

最近记录的 V1-M2 验证：

```text
API targeted pytest：39 个目标测试通过
API ruff/mypy：通过
Web targeted Vitest：3 个目标文件 / 20 个测试通过
Web lint/typecheck/build：通过
git diff --check：通过
```

### V1-M2.5 空库启动和 DataHub 工作台

完成内容：

- A 股启动引导：provider 检查、证券主数据、交易日历、日 K、复权因子、基础财务。
- `POST /api/v1/data/jobs/run` 的 `execute_now=true` 扩展到 A 股主数据集。
- DataHub 数据项管理：检索、筛选、来源选择、质量诊断、按需同步。
- DataHub 数据源管理：目录、配置、探活、证据、接口说明和原始接口入口。
- DataHub 同步与运行记录：任务筛选、分页、摘要、状态和失败线索。
- 股票投研 DataHub：provider API spec、raw fetcher、raw snapshot、adapter registry 和通用数据项落库。

最近记录的 V1-M2.5 验证：

```text
API targeted pytest：19 passed
API ruff：通过
API mypy：107 source files passed
Web DataCenter Vitest：1 file / 9 tests passed
Web lint/typecheck/build：通过，build 输出包含 /data route
本地 Next dev server /data HTTP 200 冒烟通过
git diff --check：通过
```

### 当前文档整理

完成内容：

- 合并入口、计划、交接和记录文档。
- 删除不再作为事实来源的逐步实施计划。
- 把 DataHub 运行手册从 V1-M2 专项手册收敛为 V1 DataHub 通用手册。
- 统一 README、计划、交接、架构、API、测试和部署中的当前状态。

本次文档整理完成后，应至少运行：

```bash
rg -n "<旧 DataHub 手册文件名>|<旧 V1-M2 分支名>|<旧当前范围描述>" README.md docs infra/backup/README.md
git diff --check
```

## 最近完整验证基线

最近记录的完整验证命令：

```bash
uv run --project apps/api pytest -q
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

最近记录的结果：

```text
API pytest：203 passed
API ruff：All checks passed
API mypy：97 source files passed
Web lint：passed
Web typecheck：passed
Web Vitest：21 files / 71 tests passed
Web build：passed
git diff --check：passed
```

说明：该完整结果早于当前 DataHub 可用性优化的部分最新提交。发布或合并前必须重新运行完整验证。

## 历史计划处理

旧的逐步计划目录和设计草稿目录属于阶段性执行草稿，存在以下问题：

- 多数计划的复选状态、分支名和下一步已经过时。
- 多份计划描述同一 DataHub 或前端工作台能力，容易互相冲突。
- 当前代码已经超过原计划边界，继续保留会误导接手者。

因此历史计划不再保留在当前文档体系中。需要回溯细节时，以 Git 历史、提交信息和本文件阶段记录为准。
