# 交接指南

更新时间：2026-06-03

本文件用于新会话快速接手当前仓库。长期路线图见 [路线图](roadmap.md)，执行记录见 [开发记录](change-log.md)。

## 接手先读

建议先执行：

```bash
git status --short --branch
git branch --show-current
git log --oneline --decorate -8
```

然后阅读：

```text
README.md
docs/README.md
docs/planning/roadmap.md
docs/planning/change-log.md
docs/overview/v1-blueprint.md
docs/operations/datahub.md
docs/reference/api.md
docs/operations/verification.md
docs/operations/deployment.md
```

## 当前 Git 状态

- 当前工作分支：`codex/usability-optimization`
- 当前分支相对远端：本地领先 `origin/codex/usability-optimization`
- 最新提交主题：数据源原始接口支持和数据源管理体验扩展
- V0 基础框架标签：`v0.13.0` 对应 M12 小资金实盘准备态

如接手时存在未提交改动，先判断是否属于当前文档整理或 DataHub 可用性优化，不要回退用户已有改动。

## 当前完成状态

V0 基础框架已完成，覆盖 M0-M12。系统具备从数据、研究、策略、回测、组合、风控、订单草稿、人工确认、模拟成交到复盘和部署的基础闭环。

V1 是在 V0 上继续优化的进行中计划，当前已落地或正在收口的切片包括：

- V1-M1：DataHub 基础表、基础 API、前端 `/data` 入口和前端生产化清理。
- V1-M2：TuShare/AKShare A 股真实数据入口、日 K 执行器、质量规则、股票画像 freshness 和运行手册。
- V1-M2.5：空库 A 股启动引导、DataHub 数据项管理、数据源管理、同步与运行记录工作台、原始抓取快照和通用数据项落库。

当前重点是把 V1 DataHub 可用性优化收口为稳定基线，再进入 V1-M3 公告数据。

## 关键文件

后端：

- `apps/api/app/main.py`：API router 注册。
- `apps/api/app/api/v1/data.py`：DataHub 控制面 API。
- `apps/api/app/api/v1/trading.py`：交易中心总览 API。
- `apps/api/app/api/v1/settings.py`：设置中心总览 API。
- `apps/api/app/datahub/catalog/stock_research.py`：股票投研数据项目录。
- `apps/api/app/datahub/raw_fetcher.py`：通用原始抓取。
- `apps/api/app/datahub/jobs/ashare_datasets.py`：A 股主数据、日历、复权、财务执行器。
- `apps/api/app/datahub/jobs/daily_bars.py`：日 K 执行器。
- `apps/api/app/datahub/jobs/stock_research_raw.py`：股票投研原始抓取 job。
- `apps/api/app/datahub/adapters/`：数据项标准化 adapter。
- `apps/api/app/models/datahub.py`：DataHub 模型。
- `apps/api/app/models/market_data.py`：日 K、复权因子和基础财务模型。

前端：

- `apps/web/src/features/data/data-center.tsx`：DataHub 工作台主入口。
- `apps/web/src/features/data/data-item-model.ts`：数据项筛选、摘要和默认选中逻辑。
- `apps/web/src/features/research/research-center.tsx`：研究中心。
- `apps/web/src/features/trading/trading-center.tsx`：交易中心。
- `apps/web/src/features/settings/settings-center.tsx`：设置中心。
- `apps/web/src/components/layout/workflow-tabs.tsx`：工作区导航。
- `apps/web/src/lib/api-client.ts`：前端 API client。

文档：

- `docs/overview/v0-foundation.md`：V0 基础框架范围和边界。
- `docs/overview/v1-blueprint.md`：V1 进行中优化计划的设计边界。
- `docs/planning/roadmap.md`：当前路线图和状态。
- `docs/planning/change-log.md`：分支、验证和执行记录。
- `docs/operations/datahub.md`：DataHub 运行手册。
- `docs/reference/api.md`：API 指南。
- `docs/operations/verification.md`：验证指南。

## 关键安全边界

- 真实交易默认关闭。
- 非模拟券商提交需要 `BROKER_LIVE_TRADING_ENABLED=true`，且仍受安全门和紧急停止约束。
- 安全开关更新需要 `admin` 或 `trader` 角色。
- `BLOCK` 风控结果不可批准。
- `WARN` 风控结果必须填写原因。
- 订单 `side` 只允许 `buy` / `sell`。
- 订单 `order_type` 只允许 `limit` / `market`。
- 订单批准的 `idempotency_key` 不能为空。
- 当前仍未完成真实凭证加密、真实券商 SDK、真实账户同步和真实订单状态同步。

## 常用命令

构建并启动完整开发环境：

```bash
./scripts/wealth-quant development build
./scripts/wealth-quant development up
```

查看服务状态与日志：

```bash
./scripts/wealth-quant development ps
./scripts/wealth-quant development logs
```

运行一次性测试与完整验证：

```bash
./scripts/wealth-quant test run all
./scripts/wealth-quant test verify
```

完整验证：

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

## 不要误读为已完成

以下仍属于下一阶段：

- 真实券商 SDK 或 production adapter。
- 真实凭证加密保存和轮换。
- 真实账户、现金、持仓同步。
- 真实订单状态同步。
- 小资金实盘开关运营流程。
- 生产备份 manifest 聚合。
- 系统状态页真实备份结果接入。
- CNINFO 公告、宏观、LLM Gateway、miniQMT bridge 和 V1 多层看板。

## 下一步建议

1. 先按 [验证指南](../operations/verification.md) 跑 DataHub 当前切片和完整验证。
2. 把验证结果写入 [开发记录](change-log.md)。
3. 如当前 DataHub 可用性分支需要合并，先确认文档、API、测试和部署说明一致。
4. 进入 V1-M3 前创建新分支，例如 `codex/v1-m3-cninfo-announcements`。
