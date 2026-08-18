# WealthQuant M6.11 旧 Python 研究与回测链收口

状态：已完成
最后核验：2026-08-18
适用边界：development-only 绿地迁移

## 结论

M6.11 关闭 WealthOS 内第二套 Python 量化运行时。WealthOS 不再接收、解析或执行任意 Python
策略源码，不再自行完成参数扫描、vectorbt 双跑、滚动验收或事件回测。文件系统量化开发直接导入
WealthQuant；Web 场景只通过 QuantGateway 与 Quant Worker 调用 WealthQuant 稳定契约。

本阶段没有删除数据库表、历史行或对象存储内容。旧 `JobRun`、`ResearchRun`、`RunArtifact`、
`BacktestRun` 与策略采用记录继续作为平台历史事实只读展示；人工复核和撤销既有采用关系仍归
WealthOS。旧 writer 明确 fail closed，不允许借历史模型重新产生量化技术事实。

## 已退役的可执行表面

| 层面 | 已退役内容 | 唯一替代 |
| --- | --- | --- |
| HTTP | 四个 `/api/v1/backtests/python/*` 创建入口 | `/api/v1/quant/*` |
| Job | 四类 `python_*` 新投递 | 四类原生 `quant_*` 长任务 |
| Worker | `wealth_quant.research.execute` 与旧 Research Worker 分流 | `wealth_os.quant.execute` |
| 运行时 | Python runner、vectorbt scan、walk-forward validation、engine comparison | WealthQuant 公共 API |
| 隔离服务 | `app/sandbox/*`、Sandbox Gateway、Docker socket 与专用镜像 target | 不再由 WealthOS 执行任意源码 |
| 前端 | 旧 2,500 行执行面板与 600 余行轮询/提交 hook | 小型历史只读面板；量化工作台承接新计算 |

`JobType` 中四个旧字符串暂时只用于历史 `JobRun` 查询和反序列化。Dispatcher 明确拒绝这些类型，
它们不是可提交能力，也不得重新出现在创建 API、Worker 路由或前端请求中。

## 保留边界

- `GET /backtests*`、`GET /research/history`、`GET /research/runs*` 与历史制品下载继续可用；
- `BacktestRun`、`ResearchRun`、`RunArtifact`、`StrategyVersionPromotion` ORM 和 Alembic 历史保留；
- 历史研究人工复核、既有策略采用撤销和平台业务审计保留；
- WealthOS 仍拥有 Job 生命周期、权限、用户、研究治理和业务关联；
- WealthQuant 唯一拥有新 Snapshot/Dataset、Experiment/Run、Artifact/Model 和 Backtest result。

历史兼容代码不得成为新 writer。`persist_research_run` 与 `persist_research_artifacts` 在入口处直接拒绝，
只读查询不依赖 Sandbox、FastAPI 计算或 WealthOS 内量化引擎。

## 本地与 Web 使用方式

本地开发在独立环境安装 WealthQuant，使用 `open_quant()`、数据 facade、实验/模型 facade 和回测
facade 完成全流程；策略源码、Notebook 和训练脚本留在文件系统项目中。WealthOS 的量化页提交结构化、
版本化请求，由 Quant Worker 调用同一个 WealthQuant wheel，不上传任意源码。

## 门禁

```bash
uv run --directory apps/api python -m pytest -q \
  tests/test_m6_11_legacy_python_execution_retirement.py \
  tests/test_architecture_boundaries.py \
  tests/test_wealth_quant_worker.py
uv run --directory apps/api python -m ruff check app tests
uv run --directory apps/api python -m mypy app
npm run typecheck --workspace web
python3 scripts/verify_wealth_quant_release.py
./scripts/wealth-os-ci policy
```

门禁禁止恢复旧源码、四个创建路由、旧 Celery task、Sandbox Gateway、Docker socket 挂载或前端旧
请求。首次 staging/production 部署前仍须按 M6.1 重新盘点；M6.11 不授权删除任何历史数据。
