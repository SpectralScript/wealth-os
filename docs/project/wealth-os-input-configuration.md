# OS-P02-S04 输入配置与冻结

本文保留首次交付时点的实现与阻断证据。2026-10-24 已在用户授权下[补全公共固定版本与真实 Dataset 闭环](wealth-os-fixed-dataset-completion.md)，当前状态以补全记录为准，下述首次机器证据不改写。

状态：宿主配置选择、冻结与回读已实现；固定 Dataset 构建仍受 INPUT-G01/02 阻断，**本轮不标为全部完成**。

## 开工证据与身份

在任何修改前，S03 机器记录的 78 项输入、57 项制品摘要全部匹配。原分支 `feat/wealth-quant-integration`、HEAD `4090cd04ba07241b9bd52bcbed1920970d826f40`；开工有 300 个已修改或未跟踪文件，保留前序工作，不创建新分支、不提交 commit。S10/S01/S02/S03 原始记录与制品继续保留。

开发实际加载相邻 `../wealth-quant` editable 源码 0.2.0，commit `ca38162e57ecd9d10bb69493542a149aa9c37198`，dirty；2346 个文件，内容摘要 `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de`。事实契约 v2 摘要 `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306`，开发锁摘要 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`，源码环境 `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4`。

历史 a6 wheel 摘要 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`；相邻 0.2.0 wheel 摘要 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`。它们仅核对保留身份，不参与本轮开发依赖装配或发布准入。未修改相邻量化工程、依赖声明、锁或发布风险政策。

针对当前消费者重跑候选静态预检：40 项声明、1 项缺模块、1 项动态待核实；其中新增 Universe 定义模块不在该旧 wheel 中。此报告只记录制品与当前消费面的差异，不阻断源码开发，也不构成发布许可。实际源码公共契约按下面的直接调用及 Gateway 测试核验。

## 公共契约核验与实现边界

| 能力 | 已核验的实际公共入口 | 本轮处置 |
| --- | --- | --- |
| 股票池 | `Workspace.universes.definition/schema/availability`、公共 `universe_dependencies` | 投影 explicit/research/deployable 的定义身份、用途、字段和依赖；可选择配置，未运行资格算法 |
| 特征 | `Workspace.features.definition/schema/availability/dependencies` | 选择 total_return_1d、close_to_moving_average_5d、book_to_price；只冻结默认定义，不执行计算或开放任意参数 |
| 标签 | `Workspace.labels.definition/schema/availability` | 可不选，或选三个已核验的常用收益/波动标签之一；不承诺成熟、完整或可执行 |
| 发现/准备 | 特征有 `plan/prepare/load_prepared/read_many`；Universe/Label 是具名读取及 availability，并无同名统一 discover/prepare 协议 | 以真实公共接口为准；本轮没有另建“通用准备框架”或复制算法 |
| Dataset | `Workspace.datasets.create/load`、`Dataset.select/read/verify` | 独立合成归档探针通过创建、恢复、缩小选择和读取；**生产适配未准入** |
| 固定版本绑定 | `WorkspaceConfig.data_versions`、`Workspace.data` | 源码与探针确认绑定只传给 WorkspaceData；Dataset 自动装配使用 StandardDataReader/raw，未消费该绑定，不能据配置名称推断输入相同 |
| 因子 | 当前自动评估没有固定 Dataset 消费桥接的宿主验收 | 明确标为独立未验收用途，不与模型/策略输入宣称等价 |

唯一 Gateway 新增 `describe_input_definitions`，仅在临时 Workspace 读取上述有限公共元数据；不访问用户技术目录、解析凭证或联网。默认来源 availability 仅表示能力声明，不能表示指定来源、历史区间或权限已就绪。单位仅取公共 schema，缺失显示“未声明”。35 个 Gateway 方法、57 处命名调用、4 条旧派发已重新登记；准入 11 个，旧端口阻断 24 个。

同时核对了相邻工程的 `docs/guides/dataset-snapshots.md`、`docs/guides/data-access.md` 及 Dataset/Workspace 架构说明：创建时装配与已创建 Dataset 的只读恢复是不同步骤；公开指南对具名固定版本和不查询“最新”的要求不能由一个未被自动装配消费的配置字段代替。

`InputConfiguration` 是 WealthOS 自有业务配置：保存名称、授权引用、精确 DataVersion、产品码与 DataSpec、规格/配方身份、历史要求与修订视图、可知时点、证券及左闭右开日期、所选定义及其 hash/字段/依赖、公共查询 hash 和源码身份。配置 hash 使用独立 `wealth-os.input-configuration/v1` 宿主契约；不生成或冒充 Dataset、Snapshot 或技术 Run 身份。返回 `dataset_id=null`、`dataset_status=blocked`。

保存是短宿主事务，不运行量化计算。S03 准备仍使用同一 ProgramRun、平台 Worker 和 Docker 沙箱；未来 Dataset 公共固定输入桥接准入后继续复用它们，当前不派发已知不满足准入的作业。无新队列、Worker、调度框架或技术 writer。

## 权限、不可变与有界访问

- 管理员、操作员和研究员可从已授权来源冻结配置；其它已准入读角色只能回读本人的既有配置。来源共享不自动共享配置，跨账号 ID 返回 404。
- 来源仅限 S03 受管日行情，或显式标记的独立合成契约样本。S03 引用绑定成功的准备 ProgramRun；保存与回读检查同一受管范围、版本、来源启用状态、配置 revision 和非空 quota/compliance 限制，继承 PREP-G04 的失败关闭规则。
- 0135 增加配置表和 `preparation_run_id`。从成功运行的宿主投影按引用/版本/目录/owner 回填既有 S03 关联，不改写量化技术文件；无法验证的关联保持空并阻断冻结。
- 固定版本最多 62 物理行、2 个分区、8 MiB；配置限单月、31 天、1—2 个沪深证券，至多 3 个特征和 1 个标签。继续使用 S02 8 MiB/2,000 行/512 KiB 查询上限，绝不扩大预算以绕过缺口。
- 配置正文最多 32 KiB，每主体最多 100 个，列表 keyset 分页至多 20 个。主体行锁与唯一 owner/hash 约束保证重复登记复用同一配置和一次审计；修改选择产生新配置。
- 保存和回读均使用公共 Query 校验所选证券与范围；current_restated 不能满足 complete/PIT 要求，空证券记录、未支持定义、路径/凭证额外字段明确拒绝。
- 每次回读重新核对授权、来源限制、技术描述与有界查询；源码漂移、内容损坏、失效引用不能继续显示缓存成功。冻结正文和旧配置保持不变。

## HTTP 与页面

| 接口 | 用途 |
| --- | --- |
| GET `/api/v1/data/input-configurations/options` | 有限公共定义、角色与构建阻断 |
| POST `/api/v1/data/input-configurations` | 校验并冻结来源与选择；相同内容复用 |
| GET `/api/v1/data/input-configurations` | 本人的有界配置索引 |
| GET `/api/v1/data/input-configurations/{id}` | 重新授权、验真并回读同一输入 |
| POST `/api/v1/data/input-configurations/{id}/materialize` | 检查执行准入；当前明确 409，不创建计算任务 |

页面位于标准数据的“A 股日行情 → 输入配置与冻结”，深链 `/data/assets?item=cn_a_daily_bars&feature=inputs`。选择固定版本、股票池、特征、标签、历史要求和日期；保存后显示配置身份、精确来源和使用阻断，可重新核对、另冻新配置或回到固定数据浏览。空态有准备入口，只读账号没有提交表单，未支持产品深链显示真实空态。

UI 复用已有 shadcn Field/Select/Checkbox/DatePicker/Dialog/Alert/Table；没有新增组件库或通用控件。新增 HTTP DTO 放在 API 边界，应用/领域不依赖 FastAPI 或 Web schema。

## 验证与证据

最终命令、测试数量、真实运行、Chrome 步骤、截图和身份绑定见[机器证据](wealth-os-input-configuration-evidence.json)及[证据归档](evidence/os-p02-s04-input-configuration/README.md)；可直接查看[桌面截图](evidence/os-p02-s04-input-configuration/chrome-final-desktop.jpg)和[移动截图](evidence/os-p02-s04-input-configuration/chrome-final-mobile.jpg)。验证包括 domain 非法输入、进程内应用入口、真实公共定义、公共 Dataset 探针、权限、来源限制、幂等、回读损坏、API/SQL/迁移、真实 Worker 和 Chrome 双视口。

| 检查 | 最终结果 |
| --- | --- |
| API 全量 pytest | 781 通过，0 失败、错误和跳过；包含架构、权限、公共契约、迁移及原有运行/恢复回归 |
| 真实 PostgreSQL | 106 个独立定向用例通过（104 基础 + 3 补验，其中 1 个重验）；配置并发仅一次记录/审计；另在独立数据库验收 0134→0135 精确回填、旧引用保留及回退再升级 |
| Web | 50 个文件、239 个用例通过；最终文案后定向复验 14 个通过；ESLint、TypeScript、Next 构建通过 |
| Python 静态 | Ruff 通过；mypy 252 个源文件通过 |
| 开发与门禁 | `./scripts/wealth-os-ci development` 的 editable/锁/公共样本及 12 个用例通过；以开发 Python 的 PATH 运行 policy，通过全部项目守卫、CLI、Compose 与 PostgreSQL 备份恢复脚本测试；Junit 零跳过通过 |
| 真实 HTTP/Worker | Chrome 提交 S03 准备，经真实 Redis→原有 Worker→无网络 Docker→公共发布→授权引用；回读 6 行。配置原请求重放只保留一条配置及一次审计；13 个非法输入/越权/历史/桥接场景按预期拒绝，没有额外 Dataset 任务 |
| npm audit | **发布门禁未通过**：既有 5 项（4 moderate、1 high），登记复审日期 2026-09-15 已到期，另有未登记包/advisory；依赖清单、锁与风险政策没有变化 |

关键命令为：开发环境 Python 在 `apps/api` 下执行 `ruff check .`、`mypy app` 和 `pytest tests -q --junitxml=...`；Web 执行 workspace 的 lint/typecheck/test/build；开发装配、policy、消费清单、Junit 与 audit 使用仓库统一入口。PostgreSQL 定向使用 `WEALTH_OS_EXECUTION_TEST_DATABASE_URL`，每例独立 schema；0135 演练使用单独临时数据库，均已清理。完整输出绑定在机器证据中，历史通过记录没有替代本轮运行。

### Chrome 验收

方式为 Use Computer 的 Chrome 扩展，访问 `http://127.0.0.1:3114` 的独立开发装配；最终 UI 复验使用本地 Next 构建产物。桌面 1440×900，移动 390×844。没有使用终端浏览器自动化或 mock API 截图。

| 交互或状态 | 实际结果 |
| --- | --- |
| 页面身份、非空、框架覆盖层、控制台 | URL/标题符合入口；页面有真实内容；无框架错误覆盖层；最终构建标签页 error/warn 为 0 |
| 无版本空态→准备→冻结 | 空态进入现有准备表单，选择日期和证券后真实运行成功，再从授权版本冻结配置 |
| 校验、加载与错误恢复 | 重复证券在提交前拒绝；current_restated 要求 complete 时返回明确 422；改正后冻结成功。等待时表单与来源切换禁用 |
| 公共定义与固定身份 | 选择收益特征、未来收益标签和 explicit，展开定义/依赖/字段单位；新构建标签页从服务器列表回读相同配置 hash `sha256:aeb16a724b19dc3441d9d682686b60d1a3ac8fa5784f0ab87c5582290d85216a`，Dataset 按钮禁用并列明阻断 |
| 原版本回读 | 从配置进入固定数据浏览，经公共 Query 展示相同精确版本的 6 行；单位转换来自 WealthQuant |
| 移动与键盘 | 文档宽度 390，弹层左右 16/374、宽 358、高 812；无页面横向溢出。名称→证券→开始日期的 Tab 顺序正确，日期可键盘展开/关闭；弹层关闭后焦点回到原“输入配置与冻结”按钮 |
| 只读与未支持产品 | 切换 viewer 后无提交表单、无管理员私有配置；其它产品深链显示真实空态及浏览入口。操作员/研究员的规则另由后端测试验证 |

实际准备运行 `b986fd9d-b0cb-4dac-bb5c-3b8c09e712d5`、宿主配置 `90918d00-a08b-52db-b44b-4d69aa4e3ce9`；它们来自合成 TuShare 线报文，不能作为真实市场样本。该运行冻结的代码摘要逐项匹配当前执行代码；最终构建回读没有依赖旧前端内存状态。

M6.15/17 精确登记一个新增的元数据适配模块；M6.24 仅允许新测试构造合成 Arrow 线报文。历史 a6 导入检查排除明确的源码专用模块/方法，当前源码单独验证；未迁移的 24 个旧端口仍在导入量化领域前拒绝。当前能力、事实所有权、0135 head、调用清单与遗留执行来源摘要已同步复核。

独立 Dataset 探针仅补充合成交易日历线报文，全部标准化、股票池和 Dataset 创建/保存/恢复由 WealthQuant 实现；它证明公开函数可工作，也证明配置的固定版本并未约束自动装配。它不扩大真实来源准入，不是平台已生成可执行 Dataset 的证据。S02 的合成 complete 样本同样不能自动获得研究准入。

真实来源凭证/在线采集、来源数据完整性、PIT 数据桥接、任意大版本和命名空间、模型/策略/因子执行、非开发环境与发布未验。既有 npm audit 发布阻断继续保留，本轮不修改风险政策或依赖锁来消除告警。

## 外部缺口与下一轮精确输入

| 缺口 / owner | 所需公共输入、输出与最小验收 | 阻断范围 |
| --- | --- | --- |
| INPUT-G01 / WealthQuant | 提供 Dataset 的精确上游版本消费协议：具名 DataVersion 集合及派生定义/选择、显式历史要求与截止时点；不重新选择或采集来源；返回可 load/select 的 Dataset 和实际完整版本链。最小样本含同一范围的 A/B 不同版本，指定 A 时不得使用 B；缺版本、历史不满足及不支持桥接有稳定错误；直接与 Gateway/Worker 的版本/值/hash 一致 | **S04 固定 Dataset 构建**；S05 Dataset 就绪解释、S06 完整输入闭环；P03-S02 自动固定评估桥接及 P04/P05 共用输入 |
| INPUT-G02 / WealthOS | 依赖 INPUT-G01 的精确版本及跨受管目录消费协议，接好所选 Universe/Feature/Label 的交易日历、复权及其它标准依赖的受控准备、授权与预算；每项保留精确引用。宿主不自行合并技术仓库或猜测输入映射，不以自然日或空表补成完整输入。复用已有 Worker；不要求先实现全市场/模型/投资业务 | S04 对应配置的可执行 Dataset；S05/S06 完整验收 |
| INPUT-G03 / WealthQuant 公共能力，WealthOS 验收 | 明确因子评估入口：纯 Factor.evaluate 的已对齐表，或自动评估实际固定来源；必须核对与用户所选输入一致。未接 Dataset 时保留独立输入身份，不承诺等价 | P03-S02 的固定评估用途；不阻断单独保存宿主配置 |
| PREP-G01/04、FD-G01/02/03 | 沿用 S03/S02 精确缺口和 owner：在线宿主准入、来源限制解释、全量发现/大解码与单位/原始 schema | 不因配置已保存而解除；保留原阻断轮次 |
| G01 / npm | 不可变发布包与依赖风险准入 | 首次非开发发布 |

**下一应完成的仍是 OS-P02-S04 的 Dataset 公共桥接及消费补全**。S05 的完整就绪/质量/血缘闭环尚不具备前置输入；可独立开展缺口解释，但不能将其标为主线验收通过。

补全输入为本轮源码和证据、0135 的宿主配置/原引用关联、S03 原始计划公共消费包与精确版本、S02 授权有界读取、当前唯一 Gateway/平台 Worker/沙箱，以及上述 G01 的公共契约和 A/B 黄金样本。先重新核对源码与 profile；旧配置不就地升级，不恢复旧 Snapshot DTO，不把缺口扩大为整阶段重写。
