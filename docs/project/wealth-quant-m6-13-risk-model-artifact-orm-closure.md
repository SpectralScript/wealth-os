# WealthQuant M6.13 风险、模型、制品和量化 ORM 收口

状态：已完成
最后核验：2026-08-18
适用边界：development-only 绿地迁移

## 结论

M6.13 关闭 WealthOS 内剩余的量化技术事实 writer。WealthQuant 是风险估计、因子风险、组合优化、
Experiment/Run、Artifact、模型训练与 append-only Model Registry 的唯一技术事实源。WealthOS 只负责
身份与授权、Job/Worker 生命周期、人工批准上下文、业务风险治理、候选采用/驳回和历史只读投影。

本阶段没有删除表、历史行、Alembic 迁移或对象存储内容。精确 ORM 处置由
[`wealth-os.quant-orm-disposition/v1`](wealth-quant-m6-13-orm-disposition.json) 冻结。

## 已关闭的 WealthOS writer

| 旧技术事实 | 已关闭入口 | 保留能力 | 唯一替代 |
| --- | --- | --- | --- |
| `RiskSnapshot` 技术计算 | `POST /risk/snapshots` | 历史 GET、业务 RiskCheck | `/quant/risk/*` |
| `PortfolioOptimizationRun` 新结果 | `POST /portfolio-optimizations` | 历史 GET、既有候选采纳/驳回 | `POST /quant/portfolio/optimize` |
| `FactorModelRelease` | 旧 factor-model-release POST | 历史列表 | `/quant/models/*` |
| `RunArtifact` 外部附加 | 旧直接 writer | 历史列表与受校验下载 | `/quant/artifacts/*` |
| Python `StrategyVersion` | `POST /strategies/python`、旧晋级 | 历史 GET、暂停/永久退役 | 文件系统策略项目 + WQ Model Registry |
| Strategy 健康重算 | 手工 POST 与旧 CLI | 历史检查列表 | WQ validation；后续平台 Task/Notification 投影 |

所有保留 service 名称均在入口 fail-closed，防止测试脚本、内部导入或未来 route 绕过 HTTP 删除结果。
旧 lifecycle 只允许暂停或永久退役，不能重新启用旧 WealthOS 技术版本。

## 新的单向集成面

- 风险：`POST /api/v1/quant/risk/covariance`、`POST /api/v1/quant/risk/factor`；
- 优化：`POST /api/v1/quant/portfolio/optimize`，结果不写 WealthOS 量化 ORM；
- 制品：按完整 `ArtifactRef` 检查或读取安全 JSON，不复制 payload；
- 模型：查询当前 registration、读取 append-only history、按 expected hash 乐观锁迁移状态；
- 人工采用：`approved` transition 必须带 purpose、有效期和当前 WealthOS 用户稳定引用，技术事件链仍只写 WQ；
- 长任务：Quant Worker 只保存 `JobRun`、checkpoint、稳定 run/artifact/hash 引用。

## 不变量

1. WealthOS 不写新的量化技术结果 ORM，也不复制 WQ Artifact 内容；
2. `RiskBudget`、RiskCheck、风险问题/例外等业务治理继续归 WealthOS，不等同于技术估计；
3. 历史 ResearchRun 可人工复核；复核不是创建新技术结果；
4. 既有优化候选可采纳/驳回；采纳写的是 TargetPortfolio 与决定字段，不重算候选；
5. 物理删除必须另行完成备份、保留期、引用计数和显式授权，M6.13 不提供删除命令。

## 门禁

```bash
python3 scripts/verify_wealth_os_m6_13_quant_orm_closure.py
uv run --directory apps/api python -m pytest -q tests/test_m6_13_quant_orm_closure.py
uv run --directory apps/api python -m ruff check app tests
uv run --directory apps/api python -m mypy app
npm run typecheck --workspace web
./scripts/wealth-os-ci policy
```

真实 staging/production 仍不存在；因此没有执行推送、远端发布或生产数据删除验证。
