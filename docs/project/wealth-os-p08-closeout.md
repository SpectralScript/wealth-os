# OS-P08 阶段收尾

**WealthOS 本期开发已结束，核心正式发布未验收。** S08 的源码验收继续成立。核心工作台、运行待办、授权报告、性能预算和联合恢复均有对应验收。S04 延期，AI 关闭态的核心流程已单独验收。[S08 核心验收](wealth-os-core-delivery.md) · [收尾证据](wealth-os-p08-closeout-evidence.json)

## 本轮处理

- 从干净的 WealthQuant `076989e3343e639e9254438b731ea90c616749f4` 用官方工具重建两套 wheel 与 sdist。两次构建字节一致，原库和 WealthOS 均验证了 release/v2 的八个成员及公共契约。新 wheel SHA-256 为 `884e04cf13064a40dc2eea6ecff6372eef699e34a2f141300183e1d790696c50`，manifest SHA-256 为 `1308c3b53df2b4854a3deca7101fb2303f2b1e0a68ba249b72bdb67a7d06702b`，清单声明 `internal_validation_only`。未改写相邻工作树、旧 wheel 或历史验收制品。[内部构建证据](evidence/os-p08-closeout/internal-release.json)
- 晋升同时固定 release/v2 清单与 wheel 的摘要。新增只读 `release-check`，复用 `deploy` 的制品和 Compose 预检；验证内部包在镜像或数据库操作前被拒绝。非开发环境的应用启动与 Schema 迁移统一走 `deploy` 的准入、停写、备份和 Schema 校验。
- API、研究 Worker 与 Scheduler、数据 Worker 与 Scheduler 共用切换准入配置，制品初始化绑定同一 API 镜像。已以隔离配置实际渲染 staging、production 并构造各角色的应用设置。发布健康要求 `/health` 的状态为 `OK` 且返回对应环境和版本，HTTP 200 的 `DEGRADED` 也阻断晋升。[部署手册](../operations/deployment.md)

## 剩余问题与精确交接

| 问题 | 实测证据与下一输入 |
| --- | --- |
| WealthQuant 核心依赖契约 | 在全新环境仅安装新 wheel 和发布包附带的 core requirements 后，官方 `consumer-conformance-v1` 的 `run.py` 在导入 `strategy` 经数据处理目录和 `account_trading_rules` 时失败，首个缺失项为 `numpy`。同一 wheel 显式安装已声明的 `optimization` extra 后，自检通过。WealthQuant 需让发布包声明与公开入口的实际依赖一致，并用新的精确 wheel/hash 在干净核心环境重验。 |
| WealthQuant G01 | 本轮已有可复现的内部验收包。正式候选仍需包 owner 给出其准入范围、精确 manifest/wheel、源码对应与锁，以及宿主消费可用的契约证据。换包后重验摘要，内部结果按此次身份归档。 |
| WealthOS 非开发运行时及目标验收 | 现有生产镜像仍固定历史 a6，Gateway、执行目录和隔离子进程仍验证 editable 源码。需要同一不可变 API/Worker 镜像以及目标环境受控隔离执行接线。接通后以原 ProgramRun、Gateway 和 Worker 验证提交、资源、旧制品回读、升级与回滚，并实测目标制品后端和 secret 解析。 |
| WealthAgent S04 | 仍无独立正式服务 release 与结构化策略解释、用量和隐私执行契约。取得 WA-P02/P05 交付后按原 S04 复验；AI 关闭态仍通过既有核心路径。[S04 准入](wealth-os-ai-candidate-admission.md) |

## 复验入口

`./scripts/wealth-os-ci core-delivery` 校验 42 个核心前置轮次与 708 项证据引用。`--require-release` 继续拒绝正式交付。本轮运维和发布包验证变更通过 CLI/Compose、发布预检、发布包、源码装配和架构检查。UI 继续使用 S08 的 Chrome 证据。

S07 后续预检复现了 NumPy 和 pandas 依赖缺口。正式发布的恢复条件由开发结项记录统一维护。[S07 候选复验](wealth-os-release-rollback-acceptance.md#非开发候选复验) · [发布交接](wealth-os-development-plan.md#14-收尾交接与复验顺序)
