# OS-P08-S07 部署升级与回滚验收

2026-11-25，本机源码装配下的 Schema 升级、固定结果回读和备份回滚通过。非开发发布仍处于阻断状态。源码演练和发布预检分别取证。[验收证据索引](wealth-os-release-rollback-acceptance-evidence.json)

## 发布门禁

统一 `deploy` 先复用 WealthQuant release/v2 校验器，并核对最终 Compose 中 API、平台 Worker 和调度器的同一仓库 digest、环境、连接及研究队列。候选镜像用无网络、只读临时容器验证安装归档的版本和 SHA-256，并调用原 Gateway 与 ProgramRun 执行环境目录。若仍有旧写入者、数据库连接或未终结 ProgramRun 则停止。保留现有 PostgreSQL 备份，迁移并确认 Alembic head 后才启动应用。晋升流程按同一 Git commit、应用版本、API 镜像 digest、WealthQuant 版本和 wheel/hash 从 staging 进入 production，串行处理发布并执行现有 npm 风险门禁。[部署手册](../operations/deployment.md)

本机实际渲染 staging Compose。统一角色镜像的配置通过，替换 Research Worker 镜像后拒绝。使用本机实际候选调用 `staging deploy`，缺少发布清单，在镜像拉取和迁移前退出。CLI 回归覆盖旧 Worker 暂停、运行时不匹配、Schema 检查失败以及命令顺序。npm 审计当日返回零项，现有阈值和复审日期保持有效。

## 非开发候选复验

WealthOS 基线为 `9feaa1a28c6029ea135d5f5cace18b55a93e7c41`，保留此前未提交的计划收尾改动。WealthQuant 本机和远端 main 均为 `076989e3343e639e9254438b731ea90c616749f4`。本机源码树干净，源码摘要和开发锁与原 S07 一致。远端标签检查未发现 `0.2.0`。可访问的发布包仍为 P08 的内部候选，目录中的旧 `0.2.0` wheel 缺少配套发布清单。[本次复验记录](evidence/os-p08-s07/non-development-recheck.json)

对实际内部候选重新校验了 8 个 release/v2 成员、wheel 和清单 SHA-256。洁净的独立虚拟环境直接安装该 wheel，运行其官方 conformance kit。仅 core 依赖时缺少 `numpy`，加入 `numpy` extra 后缺少 `pandas`，另建环境启用 `numpy,pandas` 后自检通过。这将 G01 的依赖问题精确到两个直接导入。正式候选仍需由 WealthQuant 声明受支持依赖、重建制品并提供正式准入及洁净环境证据。

已增加 `staging release-check --verify-image`，在发布包和 Compose 预检通过后，复用部署的离线镜像探针。使用真实内部包与隔离测试配置运行新入口，发布范围在首个 Docker 调用前按预期被拒绝。本机默认 staging 配置缺失。镜像核验、真实 S3/MinIO 与 secret provider、Worker、Schema 升级和隔离回滚等待正式候选及实际 staging。S07 与 S08 的正式门禁保持阻断。[部署说明](../operations/deployment.md)

## 源码演练

- WealthOS 分支 `feat/wealth-quant-integration`，基线 `3e1c39f5a4f586bc82d54ac8b6f88e762ebc3367`。核验并保留 S01 至 S06 现有工作树条目，按摘要检查 101 项前置证据。
- WealthQuant editable 来自干净工作树 `076989e3343e639e9254438b731ea90c616749f4`，源码 SHA-256 为 `73cbd4b0eb4e555c104a55242fc56956a24d2c2e2894863997b4f0c61f103c4d`，开发锁 SHA-256 为 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。执行环境与 S06 一致。
- 独立 PostgreSQL 16 与 Redis 7 复用 S06 的固定八行数据和 Dataset，重跑固定因子及策略。核对原结果、事件和跨账号权限后，关闭 API、Worker 与调度器，按 S06 停写契约封存数据库及四个本地目录。[备份与恢复验收](wealth-os-runtime-backup-acceptance.md)
- 将源库从 `20261125_0155` 升级到 `20261125_0156`，核对 Alembic head 和新增表。重启同一 editable 源码装配，旧结果响应与审计摘要一致，固定策略由原平台 Worker 成功执行。
- 停止升级后的应用进程，使用新 PostgreSQL、Redis 和本地目录恢复到 `20261125_0155`。升级后才产生的运行只存在于升级库。恢复环境中固定数据、制品、审计和授权与升级前一致，固定策略在隔离 Worker 再次执行成功，两条新运行均已回收隔离资源。[Schema 与应用验收证据](evidence/os-p08-s07/cutover.json)

复验时按备份手册准备独立 PostgreSQL、Redis 和本地目录，用 `alembic upgrade 20261125_0155` 准备旧 Schema，登记相同固定样本，排空和停写后联合备份。执行 `alembic upgrade head` 及 `alembic current --check-heads`，逐项回读旧结果再重跑策略。按手册把升级前备份恢复到独立目标，核对旧 revision、样本及权限。读回不一致或新运行失败时保留升级库和目标证据，确认失败阶段后再决定重试或恢复。[备份与恢复手册](../operations/backup-recovery.md)

## 非开发阻断与后续

| 责任方 | 剩余输入和验收 |
| --- | --- |
| WealthQuant，G01 | 本机 `0.2.0` wheel SHA-256 为 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`，缺少匹配的正式 release/v2 和准入。历史授权记录绑定的 hash 为 `97fe5b4e63d9f587fcba20b36c719a15de5f0307d6d45e7b56c1af81767f7847`，且未批准外部发布。需交付精确包、源码与锁对应及消费验收输入。 |
| WealthOS | 现有生产镜像配方仍固定 `0.1.0a6`，wheel SHA-256 为 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`。当前 Gateway 和 ProgramRun 只验证 editable 源码，需在 G01 交付后按唯一运行时入口接入不可变身份、冻结生产依赖并验证一致镜像。 |
| 部署目标 | 需在实际 staging 按固定 API/Worker digest 复验升降级、制品恢复和 secret 引用解析，留存现场审计、容器与配置证据。当前未覆盖远程 Actions、真实 S3/MinIO、真实 Vault 或生产发布。本轮无 UI 变更。 |

本期开发以本机源码演练和候选预检收尾。S07 非开发验收保留在未来发布流程中。取得正式 G01 制品和可用目标环境后复验 S07，通过后才进入 S08 正式签收。[开发结项与发布交接](wealth-os-development-plan.md#14-收尾交接与复验顺序)
