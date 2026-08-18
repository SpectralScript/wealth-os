# M6.6：WealthQuant 稳定公共接口

类型：跨工程接入状态
状态：WealthQuant 侧已完成
最后核验：2026-08-18

## 结论

兄弟工程 `../wealth-quant` 已实现 `QuantConfig`、`open_quant` 和 `wealth-quant.public/v1`，把数据、实验、模型、制品、回测、风险和组合能力组合为稳定 Python facade。导入、配置和打开 runtime 不依赖 WealthOS、FastAPI、SQLAlchemy、Celery 或平台进程，且不产生隐式 I/O。

WealthOS 的依赖方向仍为：

```text
WealthOS Route / Worker
  -> WealthOS application port
  -> QuantGateway adapter
  -> wealth_quant public/v1
```

M6.6 不授权 WealthOS 绕过 QuantGateway 散落导入，也不把平台权限、Task、ProgramRun、ORM、审计、真实组合账本或模型采用事实迁入 WealthQuant。

## 已冻结入口

- `quant.data`：Snapshot、catalog、有界读取、PIT、L1—L4 构建；
- `quant.experiments`：Experiment、ResearchRun 和比较；
- `quant.artifacts`：安全制品检查、回读和拒绝覆盖的导出；
- `quant.models`：固定 L4 训练与 append-only Registry；
- `quant.backtests`、`quant.risk`、`quant.portfolios`：回测、风险和研究组合；
- CLI：doctor、API manifest/diff、data catalog/read/build、runs get/list/compare、artifacts inspect/export。

公共基线由 WealthQuant 的 `docs/contracts/public-api-v1.json` 冻结。删除符号/能力、改变既有 Schema 或漂移 public API 主版本会被 `scripts/check_public_api.py` 和 CLI diff 阻断。

## 当前平台影响

- M6.6 WealthQuant 制品为 `0.1.0a2`；WealthOS 当前固定 wheel 仍为 `0.1.0a1`，public API 版本仍为 `wealth-quant.public/v1`，因此本切片不静默替换平台制品；M6.7 再显式升级 wheel/hash；
- M6.6 仅新增兼容能力和 facade，不改变现有 QuantGateway DTO、shadow 决定、writer 或事实 owner；
- 当前只有 development，M6.1 绿地状态不因 facade 完成而变成 production readiness；
- WealthOS 的完整接线进入 M6.7：数据、实验、模型、制品和长任务经 QuantGateway/Worker 调用这些入口。

## 验证证据

WealthQuant 定向测试覆盖无隐式 I/O、关闭后 fail closed、Snapshot 写读、ResearchRun、Artifact、事件回测、风险、优化、CLI 和 API breaking diff；全量 pytest、Ruff、mypy、API baseline check 与独立 wheel/sdist 构建作为 M6.6 出口。
