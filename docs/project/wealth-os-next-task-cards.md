# WealthOS 近期任务卡

类型：可执行任务队列
状态：维护中
最后核验：2026-08-11
权威范围：当前建议的十二个原子切片、代码入口、交付物、验证和停止条件

任务顺序来自[开发主计划](wealth-os-development-plan.md)，产品状态来自[需求追踪矩阵](wealth-os-requirement-traceability.md)，代码事实来自[当前实现映射](wealth-os-implementation-map.md)。未来 Codex 一次默认只领取一张卡。

## 领取规则

1. 重新核验分支和工作区，不覆盖已有改动。
2. 检查前置任务是否 `DONE`；未完成时只做不依赖的只读准备。
3. 在 commentary 中声明任务 ID、目标、非目标、风险和验证方法。
4. 交付物、测试、文档和计划状态全部完成后才标记 `DONE`。
5. 高影响用户决策未确认时标记 `WAITING_HUMAN`，继续其它安全任务。

## CARD-01：P00-G02-T03 盘点历史外部写路径

- 目标：形成 broker/order/trading/live admission/credential 的完整调用图和数据处置清单。
- 产品要求：永久排除券商登录、券商写接口和自动下单；保留手工事实、离线只读导入和对账。
- 前置：P00-G02-T01/T02 已完成。
- 首读：产品边界、实现映射、`apps/api/app/main.py`、Compose 与 `.env.*.example`。
- 代码入口：`models/broker.py`、`order.py`、`fx_conversion.py`；`api/v1/brokers.py`、`orders.py`、`fx_conversions.py`；`application/broker_operations.py`、`orders.py`；Web broker/order/trading client 与页面；Docker/Compose/scripts。
- 交付：新增 `wealth-os-legacy-execution-inventory.md`，逐项记录入口、调用方、外部副作用、数据表、调度、配置、测试、生产可达性及“保留/迁移/隔离/删除候选”。
- 验证：`rg` 覆盖 Python、TS/TSX、Compose、Dockerfile、脚本、env、CI 和文档；清单中的每个入口都有代码链接和处置分类。
- 不做：不删除代码、不改数据库、不关闭仍承载只读历史导入的路径。
- 停止条件：发现当前环境存在有效外部写 endpoint/token、真实调度或无法判断的数据删除范围时立即报告。

## CARD-02：P00-G02-T04 建立产品边界架构门禁

- 目标：让 CI 阻止新增或重新启用券商写适配器、自动订单提交和真实交易调度。
- 前置：CARD-01 完成，调用图和允许例外明确。
- 代码入口：`apps/api/tests/test_architecture_boundaries.py`、`apps/api/tests/test_data_cutover_backend_switch.py`、`apps/api/app/main.py`、Compose 和 Web navigation。
- 设计：白名单只允许明确的 legacy/read-only 模块；生产装配、路由注册、scheduler registry、Web 导航和公开配置分别建立断言。
- 交付：架构测试、必要的固定 manifest/allowlist、中文失败信息和边界文档链接。
- 验证：先证明测试可捕获一个受控注入，再恢复并运行定向测试；扫描不允许仅匹配文件名而漏掉 import/registry/profile。
- 不做：不把全部 broker 字符串一刀切禁用，因为离线账单事实仍合法；不以测试跳过代替处置。

## CARD-03：P00-G01-T03 建立事实所有权与当前模型处置矩阵

- 目标：把目标聚合与当前 ORM/domain/application 对象逐一对应。
- 前置：需求追踪矩阵和实现映射已完成。
- 代码入口：`apps/api/app/models/*.py`、`domain/data/`、`application/*.py`、Alembic migrations。
- 交付：在实现映射中增加模型级表，列出目标所有者、当前对象、重叠事实、迁移方式、写入口和只读投影；Decision、Connection、AI、Task/ProgramRun 缺失必须显式标记。
- 验证：所有当前 ORM `class ...(Base)` 都被分类；所有目标聚合都有唯一所有者；重复事实列出消除任务。
- 不做：不创建新表，不因名称相近就认定语义相同。
- 用户决策：学习对象和 Paper 模拟产物最终归属如有争议，列出选项后询问。

## CARD-04：P00-G01-T04 建立状态语义与枚举冲突矩阵

- 目标：区分对象、Task、ProgramRun、业务、确认、连接和数据质量状态。
- 代码入口：所有 model enum、Pydantic enum、`domain/data/state_machines.py`、Web types/text mapping。
- 交付：状态目录包含当前枚举、所属层、允许转换、终态、恢复动作、目标枚举和迁移风险；列出所有通用 `status` 字段的语义。
- 验证：API schema、数据库 enum/string、前端映射三侧可追踪；同名不同义和不同名同义均有处置。
- 不做：不批量改 enum，不伪造历史状态。

## CARD-05：P00-G01-T05 建立 URL 迁移清单

- 目标：为所有当前页面和导航深链指定目标入口、兼容期和退役方式。
- 代码入口：`apps/web/src/app/**/page.tsx`、`main-navigation.ts`、workflow routing、所有 `Link`/`router.push`、前端测试。
- 交付：当前 URL、目标 URL、页面类型、事实模块、跳转策略、观察期、测试和删除任务完整表；明确 `/dashboard -> /home`、`/workflows -> /tasks`、研究/量化拆分、组合/风险/决定/复盘拆分。
- 验证：`find` 得到的每个 page 均有记录；所有一级导航和快捷入口有目标；不承诺当前不存在的页面。
- 不做：不立即移动 route，不建立循环跳转。

## CARD-06：P00-G04-T02 恢复 API 工程基线

- 目标：修复已知 lint、typecheck 和测试环境阻断，为后续结构迁移建立可信基线。
- 已知线索：`apps/api/app/infrastructure/data/__init__.py` import order、`app/observability/data_platform.py` Any return、测试环境缺少 `pyarrow`；必须重新核验，不能直接假定仍存在。
- 前置：保护当前未提交改动，区分基线问题与本轮引入。
- 交付：最小修复、依赖/环境说明、定向与全量结果；若缺少外部依赖，给出可复现安装或容器路径。
- 验证：按测试指南运行 Ruff、Mypy、API tests；记录命令、通过/跳过/失败数量和耗时。
- 不做：不顺手重构业务，不通过全局 ignore 或放宽类型规则消除失败。

## CARD-07：P00-G03-T01 建立可信组合代表性样本

- 目标：为首次设置、导入、估值、风险和对账提供稳定脱敏样本。
- 产品需求：DATA-01..04、PTF-01..04/11..13、SYS-05。
- 代码入口：现有 portfolio/broker-statement fixtures、导入 schema、币种和证券主数据 fixture。
- 样本至少包含：两个账户、CNY/HKD/USD、现金、股票、基金/ETF、成本批次、费用/税、公司行动和一次手工外部事实。
- 异常变体：缺列、重复行、未知证券、错误时区、缺失汇率、数量/现金不守恒和部分失败。
- 交付：无个人敏感信息的 fixture、字段说明、预期标准化结果、金额守恒表和许可说明。
- 验证：fixture 可被现有 parser 读取或明确记录尚缺的目标 parser；hash 稳定，重复运行不改变内容。
- 用户决策：若需要贴合真实账户结构，先请用户提供脱敏字段偏好，不索取登录凭证或完整真实账单。

## CARD-08：P01-G01-T01 定义最终导航注册表

- 目标：将最终 IA 变成唯一 typed registry，先建立契约，不立即重写全部页面。
- 产品需求：HOME、各一级模块、AI 全局入口；信息架构以 `50_WealthOS/30_前端设计/10_信息架构.md` 为准。
- 前置：CARD-05 URL 清单完成；前端任务必须重读 `docs/development/frontend-ui.md`。
- 代码入口：`main-navigation.ts`、workflow definitions/routing、App Router layout、navigation tests。
- 交付：工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理、设置的 typed registry；AI 标记为全局 action。
- 字段：key、label、canonical href、page type、paths、feature flag/availability、mobile behavior、badge source、legacy aliases。
- 验证：注册表 key/href 唯一；无“工作流/学习/券商”一级项；旧 alias 可解析但不渲染；桌面/窄屏测试契约明确。
- 不做：不在 registry 中伪造尚未实现的可用页面，可使用 disabled/planned 状态。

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

## CARD-12：P01-G01-T03 建立 `/home` 兼容入口

- 目标：创建最终工作台 canonical route，并保持旧 `/dashboard` 深链可恢复。
- 产品需求：HOME-01/02/03；完整工作台功能仍由 P02-G04 完成。
- 前置：CARD-05/CARD-08；前端任务重读 UI 规范。
- 代码入口：`app/(main)/dashboard/page.tsx`、dashboard feature/read model、navigation registry、routing tests。
- 交付：`/home` 页面壳层复用当前 dashboard 投影；`/dashboard` 使用明确的服务端 redirect 或兼容页面；canonical links 改向 `/home`。
- 状态：至少保留 loading、unauthorized、empty、error 和 current summary；不得为未实现的收件箱/最近工作伪造数据。
- 验证：组件/路由测试、Next.js build；按测试指南使用 Chrome 验证桌面和窄屏、刷新、键盘焦点与旧深链。
- 不做：不同时重写 dashboard 所有业务投影，不删除 `/dashboard`。

## 完成后的队列维护

- 完成卡片后，从本文件移入“已完成检查点”或替换为下一个满足依赖的任务。
- 同步开发主计划的 CHECKPOINT、需求追踪状态、实现映射和当前变更记录。
- 若实际代码使任务范围显著扩大，应拆出新 `Txx` 或决策日志，不把多个目标隐含塞入同一 PR。
