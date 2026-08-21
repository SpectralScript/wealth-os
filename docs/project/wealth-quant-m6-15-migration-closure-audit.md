# WealthQuant M6.15 迁移关闭审计

> 历史关闭证据：本文“未创建 tag/未推送”的表述记录 M6.15 执行当时的授权边界。随后已在明确授权下
> 发布 WealthOS 分支并推送签名 WealthQuant tag `v0.1.0a6`；当前身份以 `status.md` 和远端引用为准。

状态：已完成
最后核验：2026-08-20
关闭状态：`CLOSED_DEVELOPMENT_SCOPE`
适用边界：从未部署 staging/production 的 development-only 绿地迁移

## 审计结论

WealthOS 到 WealthQuant 的 development 迁移已经关闭。迁移台账中的量化核心已有唯一目标 owner，
L1—L4、研究、模型、Artifact、回测、风险和组合研究由 WealthQuant 独立提供；WealthOS 只通过
QuantGateway/Quant Worker 消费其稳定公共接口，并继续拥有平台身份、权限、任务、研究治理、真实组合、
风险处置和投资决定。旧量化 writer 不再是可用的开发入口。

机器审计记录位于
[`wealth-os.wealth-quant-migration-closure-audit/v1`](wealth-quant-m6-15-migration-closure-audit.json)。
15 项控制中 13 项通过，staging/production 因绿地事实记为 `NOT_APPLICABLE_GREENFIELD`。WealthQuant
a6 签名提交已 fast-forward 到远端 `main`；组合控制 `M6.15-AUD-015` 保留
`NOT_PERFORMED_BY_REQUEST`，记录该次关闭审计没有执行 a6 tag、GitHub 制品发布或 WealthOS 推送。
后续明确授权已完成签名 tag 与 WealthOS 分支发布，但未改写这项历史控制结果。发布策略继续禁止
任何 PyPI 发布；development 范围没有未处置 blocker。

## 关闭依据

| 审计域 | 结论 | 持续证据 |
| --- | --- | --- |
| 独立运行 | WealthQuant 可脱离 WealthOS/FastAPI 安装、导入和运行 | 独立 `pyproject.toml`、package boundary、release smoke |
| 依赖方向 | 只允许 `wealth-os -> wealth-quant` | 源码 import 审计、随 wheel 发布的事实所有权契约与固定源码基线 |
| 发布消费 | WealthOS 精确绑定唯一 `0.1.0a6` wheel | release manifest、wheel SHA-256、`uv.lock`、public/v1 baseline |
| 平台接入 | 应用代码只有唯一 infrastructure adapter 直接导入 WealthQuant | QuantGateway、Quant Worker、Gateway/Worker 测试 |
| 数据事实 | L1—L4 Snapshot/Parquet/manifest/PIT/质量/lineage 只由 WealthQuant 写 | M6.12 门禁 |
| 量化事实 | Experiment、Artifact、Model、Backtest、Risk、Optimization 不再双写 WOS ORM | M6.11、M6.13 门禁 |
| 平台事实 | 用户、权限、Job、研究治理、真实组合、风险处置与决定仍属 WealthOS | 事实所有权矩阵与产品边界门禁 |
| 历史数据 | 历史 ORM、行和对象未被未经授权删除 | M6.5、M6.13 处置清单 |

## 精确发布身份

- package：`wealth-quant==0.1.0a6`；
- public API：`wealth-quant.public/v1`；
- wheel SHA-256：`45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`；
- fact ownership SHA-256：`2f5973fcaea7cd665250fef9774bb7c8cd10897ab47bcb8f01fd00f7725dfebd`；
- remotes：`SpectralScript/wealth-os` 与 `SpectralScript/wealth-quant`。

当前本地签名功能提交为 WealthOS `54beb5faeb4e048d2519062ec3449bc45a232af3`、WealthQuant
`8f0d8756deaa7f74ecb0580f7c5ba8d56f53d099`；后续 WealthOS 证据提交只收口这两个功能提交的基线文档，
不改变运行时代码。跨仓库证据文件、46 个 WealthQuant Python 源文件的聚合 hash、禁止反向依赖扫描与 remote 固化在
`apps/api/vendor/wealth-quant-m6-15-source-baseline.json`。因此 WealthOS 的独立 CI 不依赖 sibling checkout；
本地同时存在双仓库时还会逐文件核对。WealthQuant 远端 `main` 已固定到 a6 提交
`8f0d8756deaa7f74ecb0580f7c5ba8d56f53d099`，后续签名 tag `v0.1.0a6` 与 WealthOS 分支均已发布。
任何版本均不向 PyPI 发布，且远端 workflow 只构建并上传 GitHub Actions artifact；2026-08-20
依赖验证进一步要求 `--all-extras`，相应 workflow 证据 hash 已重新核验。

## 关闭后的维护规则

1. M0—M6.15 不再作为持续功能开发阶段；后续量化能力进入 WealthQuant 自身开发路线，平台功能进入
   WealthOS `OS01—OS07`；
2. 新量化能力必须先成为 WealthQuant 普通 Python 公共能力，再由 WealthOS Gateway/Worker 接入；
3. 不得恢复旧 writer、双写、切换后 legacy fallback、平台 Python runner 或散落 `wealth_quant` import；
4. 历史只读投影可按业务保留；物理删除必须另立任务并取得精确授权；
5. 首次 staging/production 部署是新的环境迁移生命周期，必须重新执行 M6.1，不能沿用本地绿地结论；
6. 版本升级必须替换 release manifest、唯一 wheel 和事实契约，并通过公共 API、跨工程和黄金样本门禁。

## 自动门禁

```bash
python3 scripts/verify_wealth_os_m6_15_migration_closure.py
uv run --directory apps/api python -m pytest -q \
  tests/test_m6_15_migration_closure_audit.py
./scripts/wealth-os-ci policy
```

M6.15 没有执行数据库/对象删除、远端认证、commit、push、tag、PyPI 发布或 staging/production 操作。
