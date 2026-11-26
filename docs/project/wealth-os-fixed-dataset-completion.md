# OS-P02-S04 固定 Dataset 消费闭环补全

状态：本轮有限消费范围已完成，真实运行、Chrome 与最终回归通过。本文承接[首次宿主配置记录](wealth-os-input-configuration.md)，原机器证据保留，不将当时的阻断结论改写为通过。

## 开工与工程身份

分支 `feat/wealth-quant-integration`，HEAD `79efe801a41ed778827ab2c166af87fbd868676e`；开工保留 88 个已有变更文件。前序 S06 续验的 115 项审阅输入和 80 项制品在开工时全部匹配。用户授权同时补齐相邻 WealthQuant 公共契约；相邻工程原有 21 个研究相关变更另行核验保留，没有纳入本轮开发。

实际开发直接加载相邻 `wealth-quant/src/wealth_quant`，editable 0.2.0，commit `ca38162e57ecd9d10bb69493542a149aa9c37198`，dirty。最终源码共 2348 个文件，内容摘要 `67572b77c3c469d75c756153799560f86da73823b1597011681870c9fd4a6f1a`，源码环境 `sha256:d8310ffff921eaab18749600d57450c215ee0bb303edd1adfd9f1559b5ee615d`。事实契约摘要 `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306`，开发锁摘要 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`。

历史 a6 wheel 摘要 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`、相邻 0.2.0 wheel 摘要 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` 均保留，仅作历史核对。静态候选预检为 48 项声明、1 项缺模块、1 项动态待核实，保留旧包不覆盖当前源码能力的差异，不授予发布准入；没有构建新包或修改依赖锁、发布政策。

## 两边交付与职责

| 所有者 | 本轮交付 | 约束 |
| --- | --- | --- |
| WealthQuant | `WorkspaceConfig.data_versions` 真正约束 Dataset 自动输入；新增固定读取器，按精确版本调用公共 Query | 不创建 provider，不选择同名最新版本，不回退在线来源；名称、规格、历史不满足时返回稳定错误 |
| WealthQuant | `Workspace.data.import_versions(source, ids, maximum_bytes, maximum_versions)` | 搬移原版本、来源闭包、分区和原始行序辅助对象；唯一 DataRepository writer 协调，保留内容身份；完整读取校验和预算检查先于写入 |
| WealthQuant | `data_as_of`、`required_history_mode`、`Dataset.history_mode`、`labels.standard_dependencies`、字符串 `raw.read_plan` | 固定可知时点须完整历史，Dataset 不能换截止时点；历史取整个来源链的保守结果；标签标准依赖由库声明 |
| WealthOS | 有限 `data.prepare/v2`、精确授权依赖组、`input-configuration/v2`、独立不可变 `InputDatasetBinding` | 只保存宿主配置、授权、运行与技术引用；旧 v1 配置不升级、不伪造依赖 |
| WealthOS | 同一 ProgramRun/Worker/Docker 的 `dataset.create`；Gateway `create_dataset/read_dataset` | API 只登记调用；Worker 前后复核权限、来源 revision、原准备结果与冻结正文；不复制标准读取、特征、标签、股票池或 Dataset writer |
| WealthOS | 显式构建、等待、失败重提、固定 ID 与有界预览、运行详情回链 | Dataset 保存不等于研究就绪；因子固定评估独立准入；读失败撤下缓存成功投影 |

公共固定输入错误分别为 `fixed_data_binding_missing`、`fixed_data_version_unavailable`、`fixed_data_schema_mismatch`、`fixed_data_history_unavailable`。宿主仍使用既有脱敏错误边界，不将本地路径和异常堆栈暴露到 API。

## 授权准备与不可变消费

`POST /api/v1/program-runs/data-preparations` 保留旧 v1。显式提供 `plan_ids` 时进入 v2：必须包含 `daily_prices` 和 `trading_calendar`，可再包含 `adjustment_factors`、`daily_indicators`。每项均为公共 `RawReadPlan` 的内容编号；平台不接受任意目录、Token 或技术 writer 参数。同范围的新观察使用不同计划编号，生成不同 `workspace_key`，不会覆盖 A 计划。

运营者先通过已授权的 WealthQuant 普通 Python 调用取得并关闭完整归档，再将该完整目录安装到宿主 `preparations/<workspace_key>`，之后提交上述操作。真实获取凭证仅供这次显式维护调用使用；API 和 Worker 不解析该凭证，Worker 无网络。标准数据的普通准备表单仍是 v1 日行情入口；本轮依赖组由上述有界 API/完整目录安装流程接入，没有宣称平台在线凭证托管已经完成。

冻结时从已授权的准备结果解析所选定义所需标准依赖；同组默认继承，也可用 `dependency_references` 显式选择另一个已授权组。根版本不可替换。未准备的资产按 `missing_inputs` 逐项阻断派发；不把目录声明当作实际就绪。每次回读以及 Worker 执行前后重查权限、来源 revision、配额/合规限制和精确引用。

`POST /api/v1/data/input-configurations/{id}/materialize` 只登记作业。PostgreSQL 按配置行锁串行检查成功绑定和活动作业，重复点击或并发请求复用同一作业；失败后可明确新建运行。0136 只增加输入组引用和 Dataset 绑定表，0135 旧配置正文保持原字节，没有回填假 Dataset。

Worker 在受管输出目录打开 Workspace，通过公共版本搬移复制精确来源，再按原准备范围装配，调用 `select()` 缩小为用户冻结的日期/证券；随后 `load()`、`verify()` 并核对实际消费的标准版本集合。模型和策略可以公共 `load(dataset_id)` 消费同一固定输入，后续具体模型/回测不属于本轮。

## 预算与资源生命周期

- 输入组至多 4 项；主行情限单月、31 天、1—2 个沪深证券、62 行，依赖计划最长 124 天，每项至多 2,000 行、4 分区、8 MiB。目录仍限 256 条目、16 MiB，单文件 8 MiB。
- 依赖闭包搬移最多 64 个版本、16 MiB；配置正文 32 KiB，执行正文 64 KiB；回读最多 62 行、64 字段、8 MiB，JSON 投影 512 KiB。页面样本预览使用公共输入表，标签不自动混入输入列。
- 复用固定镜像、1 CPU、256 MiB、32 PID、60 秒墙钟、10 秒 CPU、32 MiB 临时区和 32 KiB 结果输出。真实样本暴露原文件上限错误复用了结果输出预算；现在独立限制技术文件为 8 MiB，仍保留 32 KiB 输出上限，计入执行规格摘要。
- 来源完整目录只读挂载，独立 Dataset 目录可写；不挂载整个相邻工程，只挂 `src`、`pyproject.toml` 及 commit 必需的 HEAD/ref。凭证、研究数据、报告和其它宿主目录不进入沙箱。输入 Workspace、Query batch、Dataset Workspace 及文件锁均在有限调用内关闭；取消、退出和回收继续沿用平台监督器。

## 黄金样本与实际验证

真实来源为 TuShare：`000001.SZ`，2026-09-01 至 2026-10-01 左闭右开，行情、复权和每日指标各 21 行；SSE 日历计划为 2026-08-01 至 2026-10-24，公共标准结果 168 行。公共维护调用最多 4 次请求、每次最多 1 次尝试和 10 秒超时；原始获取与后续同计划离线重放均保存独立记录。

选择 `explicit`、三个特征和 `forward_adjusted_return_1d`，从完整准备窗口选择 2026-09-21 至 2026-09-24。首次沙箱因技术文件上限失败，保留原终态；修复后由 Chrome 显式新提交。独立公共 Python 调用与同一镜像的 Worker 得到相同 Dataset：

`sha256:b6e1fbc3c65493b89a2e08019ec30c4c652a36d44aaadc106f1c8d74015031a3`

三行输入数值、三行标签样本和保存/恢复/选择身份一致。另一个全新配置在空输出目录成功构建；PostgreSQL 两次并发请求只有一个作业。合成 A/B 黄金样本同时保留 B 可用而固定 A 仍读 A 的契约，不以真实样本价格未变化冒充已验证价格纠错。

Chrome 按 testing.md 验证实际冻结、显式构建、等待/禁用、失败后重提、成功预览、重开回读、运行详情、结果目录缺失及原字节恢复。桌面 1440×900，移动 390×844；移动文档宽度 390，无页面水平溢出，表格在自身容器滚动，键盘可进入并左右滚动，再 Tab 到运行链接。独立只读账号验证空态、权限及账号间缓存隔离。截图、路径、原始结果、测试命令与最终统计见[机器证据](wealth-os-fixed-dataset-completion-evidence.json)。

最终验证：API 815 项、Web 251 项、WealthQuant 定向 30 项、PostgreSQL 7 项全部通过，均无跳过；PostgreSQL 迁移往返两次保持旧配置字节。API Ruff/mypy（256 文件）、库侧定向 Ruff/mypy（2376 文件）、Web lint/类型/构建、OpenAPI/生成类型、完整 policy 门禁和差异检查通过。失败记录和修复后的复验同时保留。原六行准备样本数值与九项定义 hash 不变，源码身份相关的黄金 hash 按实际变化迁移。

## 未验证边界与下一轮输入

| 项目 | 本轮结论 | 阻断轮次与精确下一步 |
| --- | --- | --- |
| INPUT-G01 | 本轮关闭：固定输入、跨根恢复、A/B、防历史升级和真实 Worker 已验证 | S05 可以直接消费现有 Dataset，不再等待固定输入桥接 |
| INPUT-G02 | 本轮所需四类依赖与 explicit Dataset 关闭；其它选择仍逐项阻断 | research/deployable 所需证券、名称/风险警示、停复牌等尚无宿主授权准备链；启用这些选择前按库声明扩充有限准备，不阻断 explicit 路径 |
| Dataset readiness | 本轮不授予研究准入 | 下一轮 **补全 OS-P02-S05**：公共 `Dataset.readiness(ReadinessPolicy)`、组件 `read()`、manifest 来源链；展示覆盖、缺失、排除及阻断，绑定实际下游 ProgramRun 的输入引用。质量算法仍归库 |
| INPUT-G03 | 因子评估桥接独立未验收 | P03-S02 明确固定评估输入与 Dataset 的关系；不作为本轮 Dataset 前置 |
| 完整历史/PIT | 当前真实来源为 current_restated；不足时拒绝 | 首次启用真实 PIT 前须有完整历史公共样本和截止时点证据，不能倒填旧历史 |
| PREP-G01/04 | API/Worker 在线凭证、联网采集未准入；来源非空配额/合规仍拒绝 | 独立承接受控在线接入；不得移除限制来绕过 |
| S06 | 仍未整轮完成 | S05 完成后补真实完整闭环；真实两次同值观察不能充当价格修订。不同计划已能独立命名，但真实纠错路径仍须真实新观察/更正证据 |
| 发布 | 无非开发发布准入 | 不变制品、wheel、部署及 npm 风险按既有发布门禁另验收 |
| 运行平台 | 本轮真实沙箱为固定 Linux aarch64 / Python 3.12.13 镜像 | 未验证其它架构和非开发部署；不把宿主类型检查当作跨架构运行验收 |

S05 的精确输入为本轮 `input-configuration/v2`、0136 关联、真实 Dataset ID 与完整受管目录、四项标准版本及原始计划、固定源码和 profile、同一 Gateway/Worker、首次失败与新运行、缺失结果恢复、只读/双视口证据。修复数据应产生新计划、新配置/新 Dataset，原结果与旧运行保持原身份；恢复相同字节的存储可用性不重算旧结果。
