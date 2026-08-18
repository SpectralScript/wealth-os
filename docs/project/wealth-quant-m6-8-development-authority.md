# WealthQuant M6.8 development 权威切换

状态：已完成
最后核验：2026-08-18
适用边界：从未部署 staging/production 的本地 development

## 结论

development 环境中的可迁移量化核心已切换为 WealthQuant `0.1.0a3` 权威执行。WealthOS 继续拥有
HTTP、认证授权、任务生命周期、平台业务事实和人工决策，只通过 `QuantGateway`/Quant Worker 调用
WealthQuant；调用失败时失败关闭，不回退旧计算，也不双写。

切换决定为 `WA-M6.8-DEV-001`，原始证据是
[`wealth-quant-m6-8-development-authority.json`](evidence/wealth-quant-m6-8-development-authority.json)，
文件 SHA-256 为
`sha256:c41462993af498143197b6b332017bc158521813b151f92785d4dbe5acf41a4b`。development 配置同时绑定
决定引用、证据 hash、`NOT_APPLICABLE_GREENFIELD` 和精确能力清单；任一项缺失都会阻止启动。

## 权威能力与入口

| 能力 | development 权威入口 | 执行方式 | 旧入口处置 |
| --- | --- | --- | --- |
| L1—L4 Snapshot 构建 | `POST /api/v1/quant/jobs` + `quant_data_build` | Quant Worker | 平台来源、授权与资产目录保留；不另建量化 writer |
| Snapshot catalog/有界读取 | `GET /api/v1/quant/data/snapshots`、`POST /api/v1/quant/data/read` | 同步 Gateway | 只返回普通 DTO，不暴露 pandas/存储对象 |
| Experiment/ResearchRun | `/api/v1/quant/experiments*` | 同步 Gateway | 平台研究审阅事实保留 |
| 安全 Artifact | `/api/v1/quant/artifacts/inspect`、`read-json` | 有界同步读取 | 不开放 pickle、任意路径或导出回调 |
| 模型训练 | `quant_model_train` | Quant Worker | 只登记 candidate；采用仍需平台人工决定 |
| Qlib workflow | `quant_qlib_workflow` | Quant Worker | M6.8 时旧入口失败关闭；M6.9 已物理删除旧 route，历史结果可读 |
| 事件回测 | `quant_backtest` | Quant Worker | M6.8 时旧入口失败关闭；M6.9 已物理删除同步 route，历史结果可读 |
| vectorbt 快筛 | `POST /api/v1/quant/backtests/vectorbt-screens` | 同步 Gateway | 仅接受结构化请求；M6.11 后 WealthOS 不再执行任意 Python 源码 |
| 协方差/因子风险 | `/api/v1/quant/risk/*` | 同步 Gateway | 组合风险快照的 ORM、审计和业务投影仍属 WealthOS |
| 组合优化 | 既有 `POST /api/v1/portfolio-optimizations` | 同步 Gateway/CVXPY | 自动使用 development 决策；失败不回退；采纳仍需人工 |

`GET /api/v1/quant/authority` 返回每项能力的选中 backend、公共能力、optional dependency、ready 状态
和阻断原因。原生任务提交只接受四个 `quant_*` JobType，入队前完成权威检查、平台包络校验和兼容预检；
Worker 再由 WealthQuant 校验深层领域契约。

## 不属于本次切换的职责

- 外部数据源凭证、许可、调度和 `/data/sources`、`/data/assets` 平台目录；
- 用户研究项目、历史结果读取和人工审阅流程；
- 用户、权限、JobRun、审计、组合账本、风险处置和业务决定；
- 候选模型采用、目标组合采纳、调仓审批、订单及券商写入。

任意 Python 源码沙箱已由 M6.11 物理退役；其余项目治理能力是明确的平台职责，不是 legacy 量化核心后门。架构测试继续禁止 application、service、route
绕过唯一 adapter 直接导入 `wealth_quant`。

## 环境门禁与回滚

- `.env.development(.example)` 显式启用清单；API 与 Worker 通过 Compose 接收同一决定和 runtime root；
- staging/production example 显式为 `false`，并继续使用 `BLOCKED_NO_TARGET`；把 development 开关放到
  非 development 会使 Settings 校验失败；
- 公共 API、必需能力或 optional dependency 不满足时，对应新调用返回稳定失败，不回退；
- 回滚只需把 `WEALTH_QUANT_DEVELOPMENT_AUTHORITY_ENABLED=false` 并重启 API/Worker。回滚不会删除或
  反向覆盖已经形成的 WQ manifest、ResearchRun 或 Artifact，也不会影响已有结果读取和非量化功能。

首次准备 staging/production 时，必须重新执行 M6.1，只读盘点、shadow 证据和正式审批不能沿用本
development 绿地决定。

## 验证

- Settings 验证：环境、绿地状态、非空能力、已知能力、决定引用和 `sha256:` 证据；
- API 验证：权威状态、同步风险调用、原生 Job 幂等提交、Location、旧事件回测失败关闭；
- Worker/M6.4 回归：内容检查点、重试/错误映射、shadow/cutover；
- OpenAPI manifest 与 Web TypeScript 类型已重新生成；
- development/staging/production Compose 合成均通过。
