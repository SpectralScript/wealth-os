# WealthQuant M6.15 迁移关闭审计

状态：已完成
最后核验：2026-08-18
关闭状态：`CLOSED_DEVELOPMENT_SCOPE`
适用边界：从未部署 staging/production 的 development-only 绿地迁移

## 审计结论

WealthOS 到 WealthQuant 的 development 迁移已经关闭。迁移台账中的量化核心已有唯一目标 owner，
L1—L4、研究、模型、Artifact、回测、风险和组合研究由 WealthQuant 独立提供；WealthOS 只通过
QuantGateway/Quant Worker 消费其稳定公共接口，并继续拥有平台身份、权限、任务、研究治理、真实组合、
风险处置和投资决定。旧量化 writer 不再是可用的开发入口。

机器审计记录位于
[`wealth-os.wealth-quant-migration-closure-audit/v1`](wealth-quant-m6-15-migration-closure-audit.json)。
15 项控制中 13 项通过，staging/production 因绿地事实记为 `NOT_APPLICABLE_GREENFIELD`，远端 push、tag
和 PyPI 发布按用户要求记为 `NOT_PERFORMED_BY_REQUEST`；二者都没有被冒充为已验证。development
范围没有未处置 blocker。

## 关闭依据

| 审计域 | 结论 | 持续证据 |
| --- | --- | --- |
| 独立运行 | WealthQuant 可脱离 WealthOS/FastAPI 安装、导入和运行 | 独立 `pyproject.toml`、package boundary、release smoke |
| 依赖方向 | 只允许 `wealth-os -> wealth-quant` | AST import 审计、随 wheel 发布的事实所有权契约 |
| 发布消费 | WealthOS 精确绑定唯一 `0.1.0a5` wheel | release manifest、wheel SHA-256、`uv.lock`、public/v1 baseline |
| 平台接入 | 应用代码只有唯一 infrastructure adapter 直接导入 WealthQuant | QuantGateway、Quant Worker、Gateway/Worker 测试 |
| 数据事实 | L1—L4 Snapshot/Parquet/manifest/PIT/质量/lineage 只由 WealthQuant 写 | M6.12 门禁 |
| 量化事实 | Experiment、Artifact、Model、Backtest、Risk、Optimization 不再双写 WOS ORM | M6.11、M6.13 门禁 |
| 平台事实 | 用户、权限、Job、研究治理、真实组合、风险处置与决定仍属 WealthOS | 事实所有权矩阵与产品边界门禁 |
| 历史数据 | 历史 ORM、行和对象未被未经授权删除 | M6.5、M6.13 处置清单 |

## 精确发布身份

- package：`wealth-quant==0.1.0a5`；
- public API：`wealth-quant.public/v1`；
- wheel SHA-256：`3b26dde625dd56d8a5975a6678d7ba688580978f95e67102b0bdc1ae4ffe410e`；
- fact ownership SHA-256：`2f5973fcaea7cd665250fef9774bb7c8cd10897ab47bcb8f01fd00f7725dfebd`；
- remotes：`SpectralScript/wealth-os` 与 `SpectralScript/wealth-quant`。

WealthQuant 独立仓库当前尚无本地 commit，因此本审计只使用 release manifest、wheel、公共 API 和事实
契约 hash 作为关闭身份，不宣称已完成源码 tag 或远端首发。该限制不改变已验证制品的本地使用能力，
但未来远端发布必须先建立独立 source commit，再执行 tag、push、Trusted Publishing 和隔离安装验证。

## 关闭后的维护规则

1. M0—M6.15 不再作为持续功能开发阶段；后续量化能力进入 WealthQuant 自身开发路线，平台功能进入
   WealthOS `R01—R07`；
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
