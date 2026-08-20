# WealthQuant M6.9 事实归属、旧代码清理和独立发布

状态：已完成
最后核验：2026-08-20
适用边界：development-only 绿地迁移

## 结论

M6.9 将“代码在哪个仓库”进一步收敛为“事实由谁唯一写入、平台保存什么、发布制品如何进入平台”。
WealthQuant `0.1.0a4` 首次随 wheel 发布 `wealth-quant.fact-ownership/v1`；当前 `0.1.0a6` 继续独立生成 wheel、sdist 和
`wealth-quant.release/v1` 清单；WealthOS 只消费清单登记的唯一 wheel，并在 policy CI 中核对版本、
hash、锁文件、内置契约、依赖方向和已退役实现。

## 唯一事实边界

机器契约位于
[`apps/api/vendor/wealth-quant-fact-ownership-v1.json`](../../apps/api/vendor/wealth-quant-fact-ownership-v1.json)，
并与 wheel 内的 `wealth_quant/contracts/fact-ownership-v1.json` 逐字节语义一致。

- WealthQuant 唯一拥有 Snapshot/Dataset/PIT receipt、量化 Experiment/Run、量化 Artifact/Model、
  Backtest result、量化风险计算和组合研究结果；
- WealthOS 唯一拥有来源控制与凭证、用户权限与审计、JobRun、研究治理、真实组合账本、风险治理、
  投资决定和外部执行事实；
- WealthOS 对 WealthQuant 技术事实只能保存稳定引用、业务关联或可重建投影；禁止复制 canonical payload、
  双写和权威切换后回退旧 writer；
- WealthQuant 不接收 WealthOS ORM、HTTP DTO、用户/权限模型、真实账本或券商写能力。

## 已清理旧实现

| 类别 | 已退役内容 | 替代入口 |
| --- | --- | --- |
| 同步事件回测 | `backtesting/base.py`、`engine.py`、`rules.py`、`POST /backtests`、旧 service writer 与前端 client | `quant_backtest` -> Quant Worker -> WealthQuant |
| 平台内 Qlib | `research/qlib_workflow.py`、旧 `qlib_workflow` JobType/API/schema/tests、前端旧面板 | `quant_qlib_workflow` -> Quant Worker -> WealthQuant |
| Qlib Sandbox 镜像与依赖 | `qlib-sandbox` Docker target、Compose image/env、Gateway 镜像分流、平台 `qlib-native` extra/测试/skip | WealthQuant 独立 `qlib` extra；WealthOS `quant-qlib` 只装配已发布的 `wealth-quant[qlib]` |
| 旧发布制品 | WealthQuant `0.1.0a0`、`0.1.0a1`、`0.1.0a3`、`0.1.0a4`、`0.1.0a5` vendored wheel | 唯一 `0.1.0a6` wheel + release manifest |

保留的 `BacktestRun` ORM、GET 查询、ResearchRun/artifact 历史显示是平台只读投影。M6.9 当时暂留的
任意 Python 源码 Sandbox 已由 M6.11 退役；WealthOS 不再提供第二套 Python 量化运行时。Alembic
历史、development 数据库和对象均未删除。

旧同步 `POST /backtests` 与平台 Qlib workflow 路由已物理删除，因此现在由 FastAPI 返回 405，而不是
保留 409 兼容实现；新的量化写入只接受 `quant_*` 任务或 QuantGateway 端点。

## 独立发布与消费

WealthQuant tag 必须精确匹配 `v<project.version>`。独立 release workflow 先执行 pytest、ruff、mypy、
public API diff，再构建 wheel/sdist、生成并复核内容 hash、分别做隔离安装烟雾测试，并上传 GitHub
Actions artifact；tag 和手工触发均不向 PyPI 发布。WealthOS 不引用 sibling path 或源码 checkout；升级时只替换发布 wheel、
release manifest 和事实契约，然后更新精确版本与 `uv.lock`。

WealthOS 门禁：

```bash
python3 scripts/verify_wealth_quant_release.py
./scripts/wealth-os-ci policy
```

WealthQuant 发布门禁：

```bash
uv build --out-dir release-dist
uv run python scripts/release.py prepare --dist-dir release-dist
uv run python scripts/release.py verify \
  --dist-dir release-dist \
  --manifest release-dist/wealth-quant-release.json
```

本阶段只建立并验证发布能力，没有创建 tag、推送仓库或向 PyPI 执行真实发布。
