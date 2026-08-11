# WealthOS 近期任务卡

类型：可执行任务队列
状态：维护中
最后核验：2026-08-12
权威范围：当前建议的六个原子切片、已完成检查点、代码入口、交付物、验证和停止条件

任务顺序来自[开发主计划](wealth-os-development-plan.md)，产品状态来自[需求追踪矩阵](wealth-os-requirement-traceability.md)，产品边界问题来自[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)和[遗留外部执行清单](wealth-os-legacy-execution-inventory.md)，代码事实来自[当前实现映射](wealth-os-implementation-map.md)，模型 owner 来自[事实所有权矩阵](wealth-os-fact-ownership.md)，状态分层来自[状态语义目录](wealth-os-state-semantics.md)，入口迁移来自[URL 迁移清单](wealth-os-url-migration-inventory.md)。未来 Codex 一次默认只领取一张卡。

## 领取规则

1. 重新核验分支和工作区，不覆盖已有改动。
2. 检查前置任务是否 `DONE`；未完成时只做不依赖的只读准备。
3. 在 commentary 中声明任务 ID、目标、非目标、风险和验证方法。
4. 交付物、测试、文档和计划状态全部完成后才标记 `DONE`。
5. 高影响用户决策未确认时标记 `WAITING_HUMAN`，继续其它安全任务。

## CARD-08：P01-G01-T01 定义最终导航注册表

- 目标：将最终 IA 变成唯一 typed registry，先建立契约，不立即重写全部页面。
- 产品需求：HOME、各一级模块、AI 全局入口；信息架构以 `50_WealthOS/30_前端设计/10_信息架构.md` 为准。
- 前置：CARD-05 URL 清单完成；前端任务必须重读 `docs/development/frontend-ui.md`。
- 代码入口：`main-navigation.ts`、workflow definitions/routing、App Router layout、navigation tests。
- 交付：工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理、设置的 typed registry；AI 标记为全局 action。
- 字段：key、label、canonical href、page type、paths、feature flag/availability、mobile behavior、badge source、legacy aliases。
- 验证：注册表 key/href 唯一；无“工作流/学习/券商”一级项；旧 alias 可解析但不渲染；桌面/窄屏测试契约明确。
- 不做：不在 registry 中伪造尚未实现的可用页面，可使用 disabled/planned 状态。

## CARD-25：P01-G01-T02 完善导航项页面与响应式契约

- 目标：在 CARD-08 typed registry 基础上，为每个最终一级入口补齐页面类型、权限、徽标来源、空状态和移动端表现。
- 前置：CARD-08；前端任务必须完整阅读 `docs/development/frontend-ui.md`。
- 代码入口：导航 registry、layout、workflow definitions、页面状态清单和现有权限/徽标投影。
- 交付：十个入口逐项定义 canonical URL、page type、权限/可见性、badge source、empty action、desktop/mobile behavior 和 planned/disabled 解释；全局 AI 继续是 action 而非一级页面。
- 验证：typed tests 证明字段完整、权限不会只靠隐藏 UI、徽标不由前端权威计算、窄屏优先级符合页面状态清单；不要求尚未实现页面伪造可用数据。
- 不做：不在本卡创建 `/home` 或批量改写 route，不实现 Task/ProgramRun，不恢复“工作流/学习/券商”一级项。

## CARD-09：P01-G02-T01 定义 Task 领域契约

- 目标：建立用户工作事项，而非复用 WorkflowTask 或 JobRun 冒充。
- 产品需求：TASK-01/02/05/06/08/11/12。
- 前置：CARD-03/CARD-04 完成。
- 代码入口：`models/workflow.py`、`models/job.py`、workflow API/types/feature。
- 交付：ADR + domain dataclass/schema，字段至少含 trigger、business object ref、owner、priority、due_at、task status、waiting reason、unique next action、relations、timeline 和恢复动作。
- 状态：OPEN、IN_REVIEW、WAITING_HUMAN、BLOCKED、COMPLETED、CANCELLED；转换与权限显式。
- 验证：领域单元测试覆盖正常转换、等待、阻塞、取消、完成后拒绝修改和恢复动作；不建数据库迁移也可完成本卡。
- 不做：不把 ProgramRun 状态放入 Task，不让 Task 拥有业务结果。

## CARD-10：P01-G02-T02 定义 ProgramRun 领域契约

- 目标：统一程序、模型、AI 和连接器运行证据，同时保留具体领域运行。
- 产品需求：TASK-03/04/07/09/10/12。
- 前置：CARD-04，最好在 CARD-09 后。
- 代码入口：JobRun/Step、WorkflowRun、DataRun/TaskRun/Attempt、ResearchRun、Celery workers。
- 交付：ADR + domain contract，字段至少含 runner type、input snapshot refs、fingerprint、queue/lease、status、progress、logs/artifacts、findings、attempt、checkpoint、cancel/retry 和 correlation ID。
- 状态：QUEUED、RUNNING、SUCCEEDED、FAILED、CANCELLED；领域 run 可保留更细状态但必须映射。
- 验证：单元测试覆盖幂等创建、重试新 attempt、取消竞争、失败恢复和成功后产物完整性。
- 不做：不立即合并 DataRun/ResearchRun 表，不把运行成功等同业务批准。

## CARD-11：P01-G02-T03 设计运行模型兼容映射

- 目标：决定 WorkflowRun、JobRun、DataRun、ResearchRun 等如何关联 Task/ProgramRun。
- 前置：CARD-09/CARD-10。
- 交付：按对象列出“一对一/一对多/只读历史/退役”映射、迁移字段、历史状态规则、双写禁令、读投影和切换顺序。
- 关键原则：先通过关联表/read model 兼容；不直接合表，不伪造历史输入快照，不同时维护两个事实所有者。
- 验证：用现有数据 fixture 演示至少一个 completed、failed、waiting human、cancelled 和无完整证据的 legacy run 如何展示。
- 用户决策：WorkflowRun 历史详情保留期限和是否允许导出，由用户确认。

## 完成后的队列维护

- 完成卡片后，从本文件移入“已完成检查点”或替换为下一个满足依赖的任务。
- 同步开发主计划的 CHECKPOINT、需求追踪状态、实现映射、事实所有权矩阵、状态语义目录、URL 迁移清单和当前变更记录。
- 若实际代码使任务范围显著扩大，应拆出新 `Txx` 或决策日志，不把多个目标隐含塞入同一 PR。

## 已完成检查点

### CARD-26：P00-G02-T07 物理移除 PaperBroker 与真实券商连接器

- 状态：DONE（2026-08-12）。
- 交付：物理删除 PaperBroker、真实券商 HTTP/账户快照 connector、凭证仓、准入/安全门、FX 外部提交编排、broker Worker/beat、专属 UI/client/test 和外部 adapter 注入端口；订单契约收窄为 `simulated/sandbox`。
- 保护：保留 IBKR Flex/Futu 离线文件解析、broker statement、手工外部事实、对账、成交/费用/公司行动；未删除 schema、secret、备份或 Docker volume。
- 验证：只读数据审计为零行；执行边界外部写相关类别均为 0；policy 及 Docker full 通过 API Ruff/Mypy/pytest、Web 56 文件/268 测试、lint/typecheck/build，测试资源已清理。

### CARD-24：P00-G04-T05 建立备份恢复与本地演练基线

- 状态：DONE（2026-08-12）。
- 交付：[PostgreSQL 备份恢复基线](wealth-os-backup-restore-baseline.md)、custom dump、严格不可变 manifest/checksum/TOC、retention/权限/失败语义、保护性隔离恢复、verified receipt、快速负向测试和 CI 完整演练入口。
- 验证：真实 Compose 空库升级到 `20260809_0116`，3 行合成数据备份后从同一 dump 连续恢复两个新库；两次 revision、用户表数、行数和内容 hash 一致。损坏文件、源库误用、已有目标、major 不兼容、缺确认、重复写和部分失败清理均有门禁，资源已清理。
- 边界：未连接 production、未覆盖已有数据库、未删除备份；PostgreSQL dump 不包含对象存储、配置/secret、Redis、cluster role/grant 或 Git 镜像，相关完整系统恢复仍由 P07-G02 完成。
- 后续决策：CARD-24 完成后由 `DEC-20260812-03` 新增的 CARD-26 已完成，P00-G02 与 P00 已再次关闭。

### CARD-23：P00-G04-T04 建立最小 CI 必过集合

- 状态：DONE（2026-08-12）。
- 交付：[最小 CI 与耗时基线](wealth-os-ci-baseline.md)、机器 CI policy、`wealth-os-ci` 五个入口、PR/main 三层 required 门禁、周度/手工 arm64 全栈与外部 S3 扩展、精确 JUnit skip 和 npm audit fail-closed 校验。
- 验证：CI YAML/policy、16 项项目契约、负向 advisory/到期/skip、CLI、Compose 和 Web 门禁通过；linux/arm64 统一 full `465.82s` 返回 0，API/SDK `1,068 passed/2 skipped`、Web 319/319、Next.js build、成功/失败资源清理全部通过。
- 依赖处置：非破坏性 `npm audit fix` 更新 27 个传递包并把实时 41 项收敛为当前 9 个 vulnerability package/10 个根 advisory；剩余项有 owner、严重度上限和 `2026-09-15` 复审期限。JWT 测试值补足 32 字符，Web 容器/CI 固定 npm 11.12.1；未执行 breaking major 升级。
- 边界：本机 linux/amd64 仿真两次因 Docker Hub metadata `DeadlineExceeded` 未完成，未伪造 Qlib amd64 本地通过；native amd64 required job 强制安装并执行 Qlib。外部 S3 只由配置受保护 secret 的扩展 job 验收，缺 secret 直接失败。T04 当时未实施备份恢复，已由 CARD-24/T05 完成并新增第六个 CI 模式。

### CARD-22：P00-G04-T03 记录全栈运行基线

- 状态：DONE（2026-08-12）。
- 交付：[全栈运行验证基线](wealth-os-full-stack-validation-baseline.md)、API test 完整仓库上下文、PostgreSQL 历史/current schema 门禁修复、Workflow `public` schema 可逆迁移修复和 Web 跨时区稳定断言。
- 验证：`./scripts/wealth-os test verify` 在 Docker Desktop linux/arm64 完整返回 0，总耗时 `532.49s`；16 项项目门禁、Ruff、Mypy 387 文件、API/SDK 1,070 collected（1,068 passed/2 skipped）、Web 58 文件/319 测试、Next.js build、环境清理、CLI 和四环境 Compose 全部通过。宿主 Web lint/typecheck/test/build 分别为 `3.46s/1.28s/12.47s/13.63s`。
- 边界：2 个 skip 是外部 S3 环境与 arm64 Qlib 的显式平台条件；14 个 npm audit 告警、test JWT secret warning、npm 版本矩阵和 skip 策略交由 CARD-23/T04。本卡未执行 production 现场或浏览器 UI 验收，也未设计 CI/备份。

### CARD-06：P00-G04-T02 恢复 API 工程基线

- 状态：DONE（2026-08-11）。
- 交付：[API 工程绿色基线](wealth-os-api-engineering-baseline.md)、两个最小代码修复、三个测试清单 archive 路径修复、API test Docker COPY 修复、Workflow 动态编号断言及可复现 uv 环境恢复说明。
- 根因：项目 venv 是合规 Python `3.12.11` 且 lockfile 已含 PyArrow；pytest 缺包是假象，实际为 24 个 console-script shebang 指向已搬迁的旧仓库。根目录 Mypy 还未加载 API 配置，把缺失类型误报扩成 38 文件/69 错误。
- 验证：冻结 lockfile 原地重装 156 个包后旧 shebang 为 0；API+SDK Ruff 0 error、Mypy 387 文件 0 issue、pytest `1,053 passed, 17 skipped in 196.37s`。没有更改依赖声明、lockfile 或检查规则。
- 边界：17 个 skip 是既有显式平台/条件跳过，交由 T04 登记；T02 未运行或宣称 Web、Docker build、Compose 全栈和 production 绿色，下一卡为 CARD-22/T03。

### CARD-21：P00-G04-T01 记录工程基线与 CLI 入口

- 状态：DONE（2026-08-11）。
- 交付：[工程基线快照](wealth-os-engineering-baseline.md)、机器 JSON、持续校验器和 8 项定向测试；完整记录任务开始前分支/HEAD、58 个修改、104 个未跟踪条目、宿主与容器工具链、API/SDK/Web 直接依赖解算及 11 个声明文件 hash。
- 覆盖：Git 和宿主版本只作时间点证据，不门禁未来工作树；依赖、容器和 CLI 是持续契约。`scripts/wealth-os` 是四环境、15 命令的主入口；`scripts/wealth-quant` 仅为带弃用提示、固定旧 project prefix 的参数转发器。
- 验证：校验器与定向测试证明快照排序/唯一性/计数/hash 自洽、声明文件漂移失败、主/兼容入口契约和宿主版本差距显式；新增代码 Ruff/Mypy、8 项隔离测试、16 个项目机器校验、CLI/Compose shell 测试和 `git diff --check` 通过。
- 边界：宿主 Python `3.9.6` 不满足项目 `>=3.12`，npm `11.16.0` 与声明 `11.12.1` 不完全一致；API Ruff 复现 1 个 `I001`，当前不完整 uv 环境令 Mypy 报告 38 文件/69 错误且普通 pytest 在全局 conftest 缺 `pyarrow` 时中断。本卡不修复环境或宣称全量绿色，T02 必须先恢复依赖再区分代码缺陷。

### CARD-20：P00-G03-T06 建立核心页面代表性状态清单

- 状态：DONE（2026-08-11）。
- 交付：[核心页面代表性状态清单](wealth-os-page-state-catalog.md)、十个一级入口与全局 AI 的 77 个页面状态、桌面 `1440×900`/窄屏 `390×844` 契约、shadcn/ui 组件和可访问性边界、五条跨模块旅程、机器 hash 清单、校验器和 Vitest。
- 覆盖：每个表面统一具有加载、空、正常、等待人工、阻断、失败和恢复状态；桌面/窄屏保留相同事实与证据，只调整顺序和动作位置；计划 route 明确为 `PLANNED`，AI 保持全局 action；T01..T05 fixture 均被页面状态或旅程使用。
- 验证：14 项 Web 测试覆盖最终 IA、当前可用性、77 个状态、动作、响应式等价、viewport、窄屏表格、组件 allowlist、可访问性、需求 owner、旅程、永久产品边界和 manifest SHA-256；Python 校验器已接入统一 verify，Web typecheck 与 ESLint 通过。
- 边界：未新增或修改生产 route、组件、样式或 API，因此本切片不启动浏览器图形化测试；后续生产 UI 必须按清单在 Chrome 覆盖两个 viewport 和七类状态。

### CARD-19：P00-G03-T05 建立决策与复盘代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[决策与复盘代表性样本](wealth-os-decision-review-fixture.md)、冻结组合/风险快照、2 份建议/4 个建议项、1 批准/1 拒绝 Decision、1 条手工执行、2 条只读外部事实、人工对账、3 类重算、1 次复盘、1 个改进行动、6 个分层 Task、机器 hash 清单、校验器和定向测试。
- 覆盖：建议逐项接受/推迟/拒绝；Decision 显式经过 `WAITING_HUMAN`；批准只导出手工清单，拒绝不产生行动或执行；模糊外部事实等待人工且不应用；对账差异人工接受后才重算；复盘按原决策时间冻结当时可知证据。
- 验证：14 项定向测试覆盖只读重复验证、hash 漂移、更新 hash 后的语义篡改、快照/风险、等待/拒绝、人工批准、零 broker 请求/订单、模糊事实阻断、精确对账、重算、复盘、改进行动和 Task/业务/ProgramRun 状态分层；校验器已接入统一 verify。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：未新增生产 Decision/Review 模型、API、数据库迁移、Worker、外部连接或页面；历史 broker/order 对账没有扩展，正式风险—决策—手工事实由 P05 实施，统一复盘由 P06-G01 实施。

### CARD-18：P00-G03-T04 建立量化项目代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[量化项目代表性样本](wealth-os-quant-project-fixture.md)、PIT 数据快照、禁网执行环境、2 个候选策略版本、5 个 run/6 个 attempt、3 份统一指标结果、4 条比较、机器 hash 清单、校验器和定向测试。
- 覆盖：三成功、一不可重试输入失败和一取消；Worker 心跳丢失后复用冻结输入恢复并复现基线 hash；策略比较只允许版本、代码 hash 和 lookback 不同，失败/取消因无完整结果禁止比较；收益较高也不得自动排名、采用策略或创建订单。
- 验证：12 项定向测试覆盖只读重复验证、hash 漂移、更新 hash 后的语义篡改、快照/环境冻结、策略差异、失败分类、取消证据、恢复确定性、精确指标差值、不可比较路径和人工决策边界；校验器已接入统一 verify。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：未新增生产量化模型/API、数据库迁移、Worker、真实行情连接、自动晋级或页面；正式对象、实验工作区和生命周期分别留给 P04-G01/G02/G03。

### CARD-17：P00-G03-T03 建立研究项目代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[研究项目代表性样本](wealth-os-research-project-fixture.md)、2 个 Zotero 引用、2 个 Obsidian 链接、5 条正反证据、3 个连续假设版本、人工确认结论、活动与追溯期望、机器 hash 清单、校验器和定向测试。
- 覆盖：外部材料只保留稳定引用和定位，不托管正文；证据固定三条支持和两条反对并保留双时间；反方证据驱动假设两次收窄；一个 stale Obsidian 链接不破坏关系；结论保留适用范围、失效条件和人工确认，但不创建投资决定或组合事实。
- 验证：9 项定向测试覆盖只读重复验证、hash 漂移、更新 hash 后的语义篡改、外部引用边界、正反证据、假设版本、当时可知时间、连接降级和结论边界；校验器已接入统一 verify。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：未新增生产研究模型/API、数据库迁移、连接授权、外部同步或页面；正式领域、体验和连接分别留给 P03-G01/G02/G03。

### CARD-16：P00-G03-T02 建立导入失败与恢复样本

- 状态：DONE（2026-08-11）。
- 交付：[导入失败与恢复样本](wealth-os-import-failure-fixtures.md)、八个稳定失败场景、八份修复 CSV、一份双日 HKD/CNY 冻结汇率证据、机器场景清单、内外部 hash 清单、校验器和定向 parser 测试。
- 覆盖：缺列在批次前拒绝；重复行、未知证券、错误时区、汇率缺失、现金/数量不守恒进入 `blocked`；部分失败固定两条可审查行和一条拒绝行，但整批禁止部分应用。失败证据不可原地修改，修复后使用新幂等键重导并先进入 `review`。
- 验证：11 项 T02 测试与 14 项 T01 回归共同证明异常 finding/severity/row 稳定、八组恢复无 blocking、汇率证据冻结、hash 漂移失败且重复校验只读；静态校验已接入统一 verify。当时的 `pyarrow` 与 Dockerfile 历史清单路径阻断现已由 CARD-06 关闭。
- 边界：未新增生产 route、数据库迁移、外部连接或真实数据；完整预检—映射—预览—幂等写入—回滚 UI 仍由 P02-G02 实施。

### CARD-07：P00-G03-T01 建立可信组合代表性样本

- 状态：DONE（2026-08-11）。
- 交付：[可信组合代表性样本](wealth-os-representative-portfolio-fixture.md)、完全合成的 fixture 目录、标准化预期、金额守恒表、`CC0-1.0` 许可说明、hash 校验器和定向测试。
- 覆盖：3 个账户、CNY/HKD/USD、股票/ETF/基金/手工资产、6 个证券身份、9 个有来源成本批次、现金、费用/税、公司行动和带双时间/证据/人工确认的手工外部事实；另附 8 个异常变体。
- 验证：三份单币种 CSV 可由现有 parser 读取且无 blocking finding；14 项隔离测试固定标准化结果、异常 finding code、文件 hash 和重复运行不改写行为。当时的普通 pytest `pyarrow` 阻断现已由 CARD-06 关闭。
- 边界：现有 parser 不虚构 lot，也不支持多账户原子 onboarding；目标契约明确登记到 P02-G02。本切片未使用真实账户数据，未新增生产导入 route 或外部连接。

### CARD-15：P00-G02-T06 形成遗留执行与数据最终处置清单

- 状态：DONE（2026-08-11）。
- 交付：[最终处置清单](wealth-os-legacy-execution-disposition.md)及机器清单、逐表/状态/外键/源码校验器、SQLite 只读审计器和脱敏 fixture 测试；26 张表归为 `KEEP` 9、`ISOLATE` 1、`MIGRATE` 14、`DELETE_CANDIDATE` 2，另有 28 个源码路径逐项分类。
- 验证：当前 Compose 无容器；本地 SQLite 26 张跟踪表中存在 18 张、共 0 行，非 simulated 活动订单和危险 FX submission 均为 0；校验器覆盖 7 组数据、28 个源码路径、13 条状态规则、全部 ORM 外键、6 类保留策略与 9 张受保护依赖表。
- 边界：未启动已停止的旧项目 PostgreSQL 数据卷，未读取 secret，未修改数据库、旧源码、迁移或历史文件；任何物理销毁必须另行取得用户对精确对象和窗口的明确批准。

### CARD-14：P00-G02-T05 关闭真实外部写入口

- 状态：DONE（2026-08-11）。
- 交付：移除 brokers/真实 FX/转单公开 route、broker Celery registry、Compose 服务、IBKR target、公开配置和生产 Web 写入口；订单批准/撤销限定 simulated/sandbox。
- 验证：OpenAPI/route、Celery、四环境 Compose、CLI、边界门禁、305 项 Web 测试和 Next build 通过；未发起任何外部券商请求。
- 边界：旧源码、历史表和数据未删除；Docker daemon 不可用，目标环境运行态与 active/unknown submission 留待 CARD-15 只读核验。

### CARD-02：P00-G02-T04 建立产品边界架构门禁

- 状态：DONE（2026-08-11）。
- 交付：`scripts/verify_wealth_os_execution_boundaries.py`、[执行边界 allowlist](wealth-os-execution-boundary-allowlist.json)和 `test_product_boundary_architecture.py`，并接入统一 verify。
- 验证：12 类 138 个当前 surface 精确归类；17 项测试证明新增 route、外部 HTTP 写、adapter、调度、Compose 默认服务、公开配置、Web 写入口/navigation 或 broker SDK import 会失败，且直接识别 `.post(...)`、task registry 和 profile 语义。
- 边界：冻结遗留项只允许减少；合法离线事实、模拟、只读和内部决策项不得被误删。本切片未关闭现有入口，T05 仍须先核验运行态再默认关闭。

### CARD-01：P00-G02-T03 盘点历史外部写路径

- 状态：DONE（2026-08-11）。
- 交付：[遗留外部执行路径与数据处置清单](wealth-os-legacy-execution-inventory.md)和 `scripts/verify_wealth_os_legacy_execution_inventory.py`。
- 验证：25 条调用路径逐项具有入口、调用方、外部副作用、数据表、调度/配置、测试、生产可达性和处置；T04 刷新后的 5 组来源快照覆盖 51 个 API 生产文件、17 个 Web 生产文件、11 个运行配置文件、56 个测试/fixture/allowlist 和 19 个迁移文件。
- 关键事实：完整 IBKR FX 写链条件可达；基础 Compose 默认启动 broker Worker/Scheduler；Worker 处理既有 active FX submission 时不复核 live 开关。默认股票 adapter 只有内存 paper，QMT/PTrade 仍是 unavailable 只读壳，IBKR Flex/Futu OpenD 为离线解析。
- 边界：未删除代码、修改数据库、关闭路由或调用外部券商；当前工作区未发现已配置 endpoint/token，Docker daemon 不可用，因此运行容器与 active submission 仍须在 T05 前只读核验。

### CARD-13：P00-G02-T02 修正残余产品边界冲突

- 状态：DONE（2026-08-11）。
- 交付：修正数据平台的条件式真实交易与交易消费者口径、部署手册的交易准入语义，并把 IBKR/Futu 的“交易接入”和 `paper/live` 明确为遗留页面/离线来源证据；刷新[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)的来源快照和状态。
- 验证：BND-001..003、005..007 均为 `RESOLVED`，13 份文档快照一致，当前没有 `OPEN` 的直接冲突或文档歧义。
- 边界：未修改业务代码、Compose、路由或数据库；BND-004 历史运行暴露仍由 CARD-01 证明和处置。

### CARD-05：P00-G01-T05 URL 迁移与兼容清单

- 状态：DONE（2026-08-11）。
- 交付：[URL 迁移与兼容清单](wealth-os-url-migration-inventory.md)和 `scripts/verify_wealth_os_url_migration.py`。
- 验证：42 个页面、39 个主导航路径、28 个 workspace/alias、23 个深链根路径、52 个路由消费者和 60 个字面量生产文件均有目标、兼容/退役策略和后续任务。
- 边界：未移动 route、修改导航或新增 redirect；计划 URL 明确标记 `PLANNED`，历史 broker/order/execution 入口只登记只读恢复和退役方向。

### CARD-04：P00-G01-T04 状态语义与枚举冲突矩阵

- 状态：DONE（2026-08-11）。
- 交付：[状态语义目录与枚举冲突矩阵](wealth-os-state-semantics.md)和 `scripts/verify_wealth_os_state_semantics.py`。
- 验证：7 个目标状态层分别具有转换、终态和恢复动作；78 个 Python 枚举、7 个 API Literal、96 个 ORM 状态字段、135 个 schema 投影字段和 27 个 Web status-bearing 文件无遗漏登记。
- 边界：未批量修改 enum/string、数据库或历史值；目标枚举仅作为后续 Task、ProgramRun、Connection 和业务聚合契约基线。

### CARD-03：P00-G01-T03 事实所有权与当前模型处置矩阵

- 状态：DONE（2026-08-11）。
- 交付：[事实所有权与当前模型处置矩阵](wealth-os-fact-ownership.md)和实现映射中的模型级摘要。
- 验证：12 个目标事实组具有唯一 owner；43 项映射覆盖 140 个当前 ORM 类，无遗漏或重复；Decision、Connection、AI、Task 和 ProgramRun 明确标记缺失。
- 边界：未创建表、未迁移或删除数据；Paper/券商/订单混合记录仅登记临时只读保管和分类迁移方向。
