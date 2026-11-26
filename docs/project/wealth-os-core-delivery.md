# OS-P08-S08 核心平台交付

2026-11-25，按源码开发环境核对核心平台证据。正式发布与核心交付等待 S07 非开发复验。发布标识、恢复方案和验收状态见[机器证据](wealth-os-core-delivery-evidence.json)与[发布验收](../operations/release-validation.md)。

WealthOS 使用 `feat/wealth-quant-integration` 分支，在 `3e1c39f5a4f586bc82d54ac8b6f88e762ebc3367` 基线上核对并保留已有工作树条目。相邻 WealthQuant 为干净的 `076989e3343e639e9254438b731ea90c616749f4`，源码 SHA-256 为 `73cbd4b0eb4e555c104a55242fc56956a24d2c2e2894863997b4f0c61f103c4d`，开发锁 SHA-256 为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。本机与 Linux 测试容器核对结果一致。

## 核心范围

| 阶段 | 前置轮次 | 可核对的交付 |
| --- | ---: | --- |
| OS-P01 宿主运行时 | 10 | 源码装配、唯一 Gateway、平台 Worker、隔离、结果有界访问与恢复。[源码运行时](wealth-os-source-runtime.md) |
| OS-P02 数据与冻结 | 6 | 来源授权、真实归档准备、固定版本和 Dataset、质量及血缘。[阶段验收](wealth-os-p02-acceptance.md) |
| OS-P03 因子工作台 | 7 | 固定因子结果、IC、分组收益、明细及比较。[因子工作台验收](wealth-os-factor-workbench-acceptance.md) |
| OS-P04 策略与回测 | 8 | 策略包与固定申请、策略运行、回测明细、比较及复核。[策略验收](wealth-os-strategy-mvp-acceptance.md) |
| OS-P06 周期运行 | 5 | 计划、补跑、通知、异常恢复和周期闭环。[周期闭环验收](wealth-os-automation-cycle-acceptance.md) |
| OS-P08 工作台与运维 | 6 | 本人工作台、待办、授权报告、性能、联合恢复及部署预检。S07 源码演练通过，非开发验收待补。[升级与回滚](wealth-os-release-rollback-acceptance.md) |

42 个核心前置轮次均有证据入口，逐项校验历史清单中 708 项制品、截图和固定样本的 SHA-256。早期 wheel 阶段以对应历史证据留存，当前运行时采用 P01-S10 与本轮的 editable 源码复验。扩展状态按各履历维护。P05 模型和 P07 投资业务已有源码验收记录，P06-S03 连续模拟等待 SIM-G01，P08-S04 候选解释等待 WealthAgent 发布与公共契约。[模型收尾](wealth-os-model-closeout.md) · [投资收尾](wealth-os-p07-closeout.md) · [连续模拟](wealth-os-continuous-simulation.md) · [AI 准入](wealth-os-ai-candidate-admission.md)

## 复验方法

1. 记录分支、工作树、相邻 WealthQuant 源码和锁的实际身份。运行开发装配检查、CI policy、API 与 Web 门禁。检验非开发发布时另取对应 release/v2、wheel/hash 与不可变镜像证据。
2. 用独立 PostgreSQL、Redis 和本地运行时目录，复用 S06 的固定八行数据与 P04 授权行情。通过原平台 Worker 生成因子、策略和固定回测，用实际 API 与 Chrome 对照技术结果、权限和恢复动作。
3. 按[联合备份恢复手册](../operations/backup-recovery.md)以及[S07 升降级验收](wealth-os-release-rollback-acceptance.md)复核恢复后的应用、Schema、制品及 Worker 回执。

本轮在独立 development 环境使用无头 Google Chrome，覆盖 1440×900 和 390×844。键盘可打开风险表单、纠正非法 JSON、提交真实运行。复验发现 Escape 关闭后焦点丢失，修复后焦点回到发起按钮，组件回归用例也通过。浏览器另核对八行固定预览、因子图表与明细、策略信号与导出、真实来源撤权返回 403、窄屏读取 503 后可键盘重试、回测单笔模拟成交明细和第二账号隔离。[Chrome 复验记录](evidence/os-p08-s08/browser.json)

实际 API 回读风险、因子、策略和固定回测四条结果，核对源码执行身份、越权拒绝及 Worker 回收审计。仅在隔离库模拟风险投影缺失，原接口成功重建，重复调用复用投影且审计只登记一次。联合备份与 Schema 回滚复核沿用 S06 和 S07 的原始隔离演练证据。[实际运行记录](evidence/os-p08-s08/runtime.json)

全量 API 在隔离 Linux arm64 容器按六组运行同一批用例，970 项通过，零跳过。当前 Web 工作树 302 项测试通过，Lint、类型检查与生产构建通过。CI policy、12 项源码装配测试、5 项核心交付校验测试和 npm 审计均通过。[自动化结果](evidence/os-p08-s08/automated.json)

```bash
./scripts/wealth-os-ci development
./scripts/wealth-os-ci policy
./scripts/wealth-os test verify
./scripts/wealth-os-ci core-delivery
./scripts/wealth-os-ci core-delivery --require-release
```

`core-delivery` 校验开发计划覆盖、前置及本轮证据摘要，并输出 S07 准入状态。`--require-release` 在 S07 准入后还会核对 S08 的非开发复验。保留当前清单的 `verification` 与证据成员供源码验收回查。

正式复验时，在 S08 清单记录 `release_verification.s07_manifest_sha256`，值为实际准入的 S07 清单 SHA-256。将同一候选的 API、Web、CI 门禁、Chrome 和恢复结果放入 `release_verification.checks` 的 `api`、`web`、`policy`、`chrome`、`recovery` 条目。每项包含 `status`、项目内证据 `path` 和 `sha256`。门禁要求五项都为 `passed` 且文件摘要匹配；更换 S07 候选后需按新身份复验。

## 正式发布的剩余工作

S08 源码验收当时的 `0.2.0` 候选缺少对应发布清单。随后重建的内部包通过完整性检查，洁净环境复验定位了公开入口的 NumPy 和 pandas 依赖。正式镜像、目标 S3/MinIO 与 Vault、staging 晋升和生产切换未验收。[S07 候选复验](wealth-os-release-rollback-acceptance.md#非开发候选复验)

本期开发在源码验收完成后结项。未来发布须先取得 WealthQuant 正式制品，通过 S07 非开发复验，再用同一候选完成 S08 正式交付验收。[开发结项与发布交接](wealth-os-development-plan.md#14-收尾交接与复验顺序)
