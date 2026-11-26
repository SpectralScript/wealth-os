# OS-P02-S05 就绪、质量与血缘

状态：固定来源检查、就绪边界解释、本人影响配置及恢复入口已实现，自动化与真实 HTTP/Worker 验证通过；Chrome 因 Mac 锁定未验收。INPUT-G01/02 仍阻断实际 Dataset、研究质量和下游运行影响，**宿主完整验收与整轮均未标为完成**。

## 开工身份与前置

修改前逐项验证 S04 的 106 项审阅输入和 58 项制品，全部匹配。原分支 `feat/wealth-quant-integration`、HEAD `4090cd04ba07241b9bd52bcbed1920970d826f40`，保留 371 个既有变更文件；未创建分支或 commit。S04 状态为 `PARTIAL_PUBLIC_CONTRACT_BLOCKED`，不能借用其宿主配置成功作为 Dataset 已生成的证明。

实际导入相邻 WealthQuant editable 0.2.0：commit `ca38162e57ecd9d10bb69493542a149aa9c37198`、dirty、2346 文件，源码摘要 `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de`；事实契约摘要 `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306`；开发锁 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`；运行环境 `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4`。均与 S04 相同。

保留 a6 wheel `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`，相邻 0.2.0 wheel `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`；它们未用于依赖装配。本轮重跑静态候选预检，41 项声明、1 项缺模块、1 项动态待核实；该旧 wheel 的结果不代替实际源码公共契约，也不阻断开发。未改量化工程、依赖清单、锁、运行目录准入或风险政策。

核对根工程边界、WealthAgent 当前计划与 WealthQuant 公共指南/源码。相邻 WealthQuant 当前项目导航已把旧计划归档，根 README 所指的 `docs/project/development-plan.md` 不存在，不能拿旧归档计划当作新增契约已交付的证据；本轮行为以实际公共 API 与下面的直接黄金探针为准。

## 实现与职责

| 展示或动作 | 实际依据 | 明确边界 |
| --- | --- | --- |
| 版本、配方、直接版本边与采集边 | `Workspace.data.describe(DataVersionId)` 的公共 `DataLineageGraph` | 只投影元数据；不解析私有 manifest、索引、配方参数、凭证或路径；上游 hash 不授予正文读取权 |
| 来源记录、原始版本、采集时刻与物理行 | 公共 `SourceSnapshot` | 采集时刻不等于历史可知时刻；不推断真实市场完整性 |
| 根版本内容回读 | 公共 `Query` 的 physical_history，固定版本全部声明业务时间、全部有限字段 | 最多 62 物理行、2 分区、8 MiB；核对回读数与声明行数；只验证根版本正文与血缘元数据，不声称验真所有上游正文 |
| 研究就绪、覆盖、缺失 | 应来自真实固定 `Dataset.readiness()` | 尚无准入 Dataset，返回 `status=not_evaluated`，`ready/coverage/missing=null`；不能用 6 行回读成功或未知数值 0 代替质量判断 |
| 未绑定依赖 | 已冻结公共定义的 `input_assets` | 区分已选择的来源和未绑定版本；已选日行情也没有被 Dataset 消费，不拼接虚假依赖闭包 |
| 影响配置 | WealthOS 本人配置对当前同一授权引用/版本的既有绑定 | 至多扫描本人 100 个、每个 32 KiB；每页至多 20，Web 为 10；不显示他人配置，不宣称全局血缘 |
| 准备与下游运行 | 已成功的宿主准备绑定；本人 ProgramRun 详情入口 | 共享来源不共享运行；尚无准入 Dataset 消费者，明确 `downstream_status=not_admitted`，不把空列表显示为“没有受影响运行” |
| 恢复 | 已有 S03 准备表单、S04 新配置冻结、平台 Worker | 新选择产生新版本引用及新配置；旧配置与旧运行结果保持原身份，不就地重算、改写或降低质量阈值 |

唯一 Gateway 新增 `inspect_data_version`，复用现有固定数据适配模块；共 36 方法、58 命名调用、12 准入、24 旧端口阻断，4 条旧派发未恢复。新增 HTTP DTO 位于 API 边界；没有新增 ORM、迁移、质量缓存、Worker、队列或量化 writer。标准化、股票池、特征、标签、Dataset 和 readiness 算法仍只由 WealthQuant 提供。

检查先核对配置、授权和冻结查询，再调用公共检查，接收前重验账号、共享、精确版本、受管目录及来源 revision/政策。来源停用、配置变化、非空 quota/compliance、源码漂移、损坏和超预算失败关闭。公共来源链限既有不可变归档小命名空间：256 条目、单文件 8 MiB、总 16 MiB、无符号链接/特殊文件；投影至多 64 版本/64 采集记录、128 边、128 KiB。历史的任意命名空间/大版本缺口未解除。

公共质量黄金样本直接调用 `wealth_quant.datasets.assess_readiness`，包含 2 个应有样本、1 个缺失、50% 覆盖和 current_restated；库返回阻断，`require_ready()` 明确失败。此样本是独立合成契约证明，绝非当前配置的质量报告；平台没有复制判断逻辑。

桥接后的 S05 补全必须绑定同一 Dataset 身份和选择，原样消费公共 `checks`（year、feature、expected、available、missing、not_known、duplicate、coverage）、`exclusion_counts`、blockers、warnings 与 ready；不能在宿主重新平均成另一套覆盖口径。质量策略随输入冻结，服务端在下游执行前调用公共 `require_ready()`；不能自动丢弃问题年份、删除缺失样本或降低阈值来通过门禁。

## API 与页面

GET `/api/v1/data/input-configurations/{id}/inspection?cursor=&limit=20` 是只读、有界的宿主投影。继续使用现有 `/materialize` 的 409 阻断，没有 `force` 或忽略质量的参数。

标准数据 → A 股日行情 → 输入配置与冻结 → 回读本人配置 → “检查就绪、质量与血缘”。页面展示执行阻断、未知指标、当前重述/PIT 限制、公共来源链、本人影响配置、来源准备运行和恢复动作。每次刷新隐藏旧结论并重新授权；错误时不保留缓存成功结果；账号/角色变化隔离查询缓存。无授权写角色不显示准备或冻结恢复动作。

复用现有 shadcn Card/Alert/Badge/Table/Button/Dialog，未增加依赖或手写基础控件。元数据折叠项可用键盘展开，长 hash 换行，影响表在自身容器横向滚动。

## 验证

当前检查、真实运行和浏览器阻断绑定于[机器证据](wealth-os-input-readiness-evidence.json)与[证据归档](evidence/os-p02-s05-input-readiness/README.md)。按[测试指南](../development/testing.md)运行当前工作树，历史通过结果没有替代本轮检查。

| 检查 | 实际结果 |
| --- | --- |
| API 全量 | 最终 803 例通过，0 失败、错误、跳过；包括本轮 22 例输入检查及既有架构、权限、准备、运行、恢复和迁移测试 |
| 真实 PostgreSQL | 128 个独立定向用例通过，无重复、无跳过；覆盖本人/共享权限、停用/政策、损坏/预算、当前重述、合成 complete、新版本恢复和旧结果保留 |
| Web | 最终 51 文件、246 用例通过；ESLint、TypeScript、Next 构建和 UI 结构扫描通过。恢复动作使用现有 CardFooter，官方 CLI 文档已核对，未新增或覆盖基础组件 |
| 静态与门禁 | Ruff、mypy 253 文件、源码开发装配及 12 例、policy、消费清单和 Junit 零跳过通过 |
| 真实运行 | 专用临时环境经 HTTP→Redis→既有 Worker→无网络 Docker→公共发布→宿主授权引用；检查根版本 6 行、3 个版本和 2 条采集记录；当前代码摘要匹配冻结 profile |
| HTTP 权限与恢复 | 5 项越权/游标/预算/绕过构建请求按预期拒绝；同配置重放只有一次冻结审计；源码路径故障返回 503，恢复后配置 hash 与公共报告相同，不改来源、配置或运行结果 |
| 公共黄金探针 | readiness 的 50% 覆盖/缺失/严格历史阻断直接来自库；S04 Dataset 探针随本轮全量重跑，固定 data_versions 未约束自动装配的结论未变；均非宿主 Dataset 准入证明 |
| npm audit | **既有发布门禁失败**：5 项（4 moderate、1 high）、复审日期 2026-09-15 已过期及未登记包/advisory。依赖清单、锁和风险政策未变，不把失败转成通过 |
| Chrome | **未验收**：Use Computer 明确报告 Mac 锁定、自动解锁失败并要求手动解锁；已发送解锁请求，本轮尚未收到回复。没有成功的页面、截图、双视口、键盘/焦点或 console 断言 |

初次全量 801 例中，补充测试后消费清单摘要未及时同步，1 例守卫失败；核对变更并登记摘要后完整重跑 803 例通过，两次原始结果均保留。没有跳过、自动重跑掩盖或放宽断言。

主要命令为 `./scripts/wealth-os-ci development`；开发 Python 在 `apps/api` 下执行 Ruff、mypy、全量 pytest；Web 执行 workspace 的 lint/typecheck/test/build。policy 使用开发 Python 的 PATH，PostgreSQL 定向通过 `WEALTH_OS_EXECUTION_TEST_DATABASE_URL` 在每例独立 schema 运行，API 以 Junit 核对零跳过。原始输出在上述归档中。临时服务、容器、账号和私有目录已清理，未修改用户持久数据库。

### Chrome 续验输入

[测试指南的前端图形化测试](../development/testing.md#前端图形化测试)要求通过 Use Computer 或 Chrome 插件在 Chrome 完成。本轮两次扩展操作超时后，原生 Use Computer 明确识别锁屏；不能把 HTTP、组件测试、构建或 S04 历史截图当作本轮图形化结果。没有使用终端浏览器替代验收，也没有生成模拟截图。

解锁后在新的专用临时装配续验：路径 `/data/assets?item=cn_a_daily_bars&feature=inputs`，先经既有准备/冻结入口取得同样有限的合成来源，再回读配置并展开检查。核对未知覆盖/缺失、真实来源链、本人影响配置、准备运行链接与新输入恢复；故障后旧结论隐藏且恢复可用；只读账号无提交入口与他人缓存；桌面 1440×900、移动 390×844，检查长 hash、表格滚动、键盘、焦点和 console。使用当时源码/profile 重新冻结输入，不能复用已清理数据库中的运行 ID。

## 缺口与下一可开始轮次

| 缺口 / owner | 精确交付及验收 | 阻断范围 |
| --- | --- | --- |
| INPUT-G01 / WealthQuant | 沿用 S04：具名精确 DataVersion 集合到 Dataset 的公共消费桥接、历史/as_of、真实完整来源链与稳定错误；A/B 样本指定 A 不得自动采用 B，create/load/select 的实际输入一致。当前 data_versions 只约束 WorkspaceData，未约束 Dataset 自动装配 | S04 Dataset；S05 真实 readiness/覆盖/缺失及 S06 完整输入；后续固定因子、模型和策略输入 |
| INPUT-G02 / WealthOS，依赖 G01 | 复用 Worker 补交易日历、复权及所选定义的授权准备、预算和跨受管目录的精确版本消费；不复制技术仓库，不用自然日或空表补齐。接好 Dataset 后消费公共 readiness，阻断不可忽略，修复生成新引用 | S04 对应 Dataset、S05 完整验收、S06 |
| 真实下游影响绑定 / WealthOS | Dataset/因子/策略等消费者准入时，把精确输入引用随既有 ProgramRun 冻结；按本人权限、有界索引回查。已有准备运行只是生产者，不冒充受影响下游 | S05 下游影响；随对应消费者轮次接入，不提前重写整个运行系统 |
| INPUT-G03、PREP-G01/04、FD-G01/02/03 | 沿用前序 owner、公共输入和阻断轮次；本轮仅缩小范围内恢复版本血缘，未开放全局发现、大解码、真实来源采集或 PIT 研究 | 见 S04/S03/S02，不因检查页可用而解除 |
| G01 / npm 风险准入 | 首次非开发发布另验不可变制品及风险；当前依赖锁/政策未改 | 首次非开发发布 |

**当前可直接续做的是 OS-P02-S05 的 Chrome 验收，需先手动解锁 Mac。下一主线仍是补全 OS-P02-S04**，准确输入为：G01 公共桥接与 A/B 黄金样本、G02 授权依赖版本、0135 配置/准备关联、S05 检查投影和直接公共 readiness 黄金样本、同一 Gateway/ProgramRun/Worker/沙箱。然后补 S05 的真实 Dataset readiness 与下游绑定验收，再进入 S06 完整输入闭环。当前允许继续独立宿主切片，不把本轮或 P02 整阶段标为完成。
