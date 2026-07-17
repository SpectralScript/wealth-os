# 变更记录

类型：项目历史
状态：追加维护
最后核验：2026-07-15
权威范围：已完成的重要阶段、验证基线和文档决策

本文记录可复用的阶段事实，不替代 Git 提交历史，也不维护未来计划。详细代码变化以 Git 为准，当前能力以[当前状态](status.md)为准。

## 2026-07-15：投资决策闭环、跨页面连续性与模拟账本初始化

- 将今日总览的静态五步入口升级为六阶段状态机，按 `completed`、`action`、`waiting`、`blocked` 展示真实进度。
- 首页首屏新增“当前任务”，直接说明状态证据、门禁原因和下一步；异常优先级以紧急停止、安全与数据阻断为先。
- 首页补充市场、基础标的、候选池、策略和回测快照，用真实研究准备度决定流程状态。
- 新增模拟投资账本初始化接口和对话框，原子创建投资组合与 `simulated` 现金账户，明确不连接券商、不开放实盘。
- 将原先与指标卡并列的静态流程收拢为主工作流，指标与优先队列降为证据和异常辅助信息。
- 打通研究信号、订单计划、订单执行、成交记录和单笔复盘的可见决策来源；成交后可直接进入对应复盘。
- 数据、研究、交易和复盘工作区统一增加“返回今日任务”，局部任务完成后可回到首页继续主流程。
- 研究回测、参数扫描、策略保存和数据同步统一展示运行状态并互斥提交，错误状态直接提供数据依赖核验入口。
- 新增[投资决策工作流](../overview/investment-workflow.md)，统一首次使用、日常闭环、页面职责、门禁与分阶段优化方案。

验证结果：后端 365 项 pytest、Ruff、mypy（126 个源码文件），前端 310 项 Vitest、ESLint、TypeScript 和 Next.js production build 通过；UI 规范扫描与 `git diff --check` 通过。通过 Chrome 完成“成交记录 → 返回今日任务 → 投资决策闭环”的真实导航验证，并复核模拟账本对话框提交、首页状态刷新和设置中心账户回显；本轮控制台无应用错误或警告。

## 2026-07-14：前端全页面体验审计与共享层优化

- 在真实 development 环境中通过 Chrome 审视公开首页、认证页、今日总览、研究/交易/复盘/数据/设置中心全部子页及标的详情，共覆盖 28 个页面或关键状态。
- 统一收紧工作台标题、内容间距和信息块视觉层级，并为指标与只读信息补充 `dl`、`dt`、`dd` 语义。
- 修复今日总览五列指标卡在较窄桌面宽度下逐字换行的问题，指标卡改为分级响应式列数和纵向动作布局。
- 优化主壳内容宽度、移动端内边距与每日操作栏密度；补充减少动态效果偏好、文字渲染和文本选择样式。
- 将标的详情加载失败从单行错误提升为带页面身份、目标标的和恢复入口的可操作错误状态，并补充注册密码要求说明。

验证结果：Web ESLint、TypeScript、306 项 Vitest、Next.js production build、UI 规范扫描和 `git diff --check` 通过；Chrome 覆盖 1368px 桌面、768px 窄桌面及 400×728 移动设备视图，控制台仅有 React development 提示，无应用错误或警告。

残余风险：本轮以本地 development 与空库/最小数据状态为主，未覆盖 Safari、Firefox、真实券商连接、长列表和大规模真实行情数据下的视觉密度；发布前仍需按发布验收执行生产配置和真实数据冒烟。

## 2026-07-14：文档体系重组

- 建立“总览设计、开发指南、运维手册、参考契约、项目状态、历史档案”六类文档边界。
- 将 V0/V1 重复说明合并为稳定的产品边界，并把版本演进移入历史档案。
- 将工程设计和系统架构的重复内容拆为系统架构与领域模型。
- 将交接信息并入当前状态，避免分支和完成度在多处漂移。
- 将本地开发、备份恢复补入运行手册，并将完成的 Compose 设计与实施方案归档。
- 建立主题权威来源、文档生命周期和维护检查规则。

后续复核进一步修正了首轮结构中的兼容性妥协：

- 删除 `docs/frontend_ui_guidelines.md` 一级专项入口，将规范合并为 `development/frontend-ui.md`。
- 将本地开发与测试从 `operations/` 迁入 `development/`。
- 将生产迁移、配置和路由冒烟拆为独立的 `operations/release-validation.md`。
- 将 `planning/` 更名为职责更准确的 `project/`。
- 合并重复的 Compose 设计与实施计划为单份历史记录。

验证要求：Markdown 相对链接、旧路径引用、`git diff --check` 与文档事实扫描必须通过。

## 2026-07-14：四环境 Compose 统一运行架构

- 以 `compose.yml` 为公共层，建立 development、test、staging、production 覆盖文件。
- `scripts/wealth-quant` 成为 Compose 组合、测试和发布的统一入口。
- API/Web Dockerfile 改为 development、test、production 多阶段构建。
- test 环境一次性运行并清理；staging/production 复用 Caddy 部署拓扑。
- 建立环境模板、secret 校验、production 高影响操作确认和部署前备份。

详细背景、设计决策和实施结果见[Compose 统一运行架构记录](../archive/2026-07-14-compose-runtime-architecture.md)。

## V1 数据与工作流增强

### DataHub 基础

- 建立 provider、job、quality issue、lineage、source selection、raw snapshot 和通用 data item 模型。
- 新增 `/api/v1/data/*` 控制面和 `/data` 前端入口。
- 清理前端固定样本行情和固定默认证券。

### A 股真实数据入口

- 建立 TuShare fetch contract、fixture normalizer 与 token 配置。
- 建立 AKShare supplemental provider 和部分 fallback 能力。
- 增加 A 股证券、交易日历、日 K、复权因子和基础财务执行器。
- 股票画像和自选股展示数据新鲜度与开放质量问题。

### 空库启动与 DataHub 工作台

- 增加 A 股启动引导和 `execute_now=true` 数据任务。
- 拆分数据项、数据源、同步与运行记录工作区。
- 建立 provider API spec、raw fetcher、raw snapshot、adapter registry 与 `data_item_records` 链路。
- 建立 `/research`、`/trading`、`/settings` 工作流中心。

阶段性验证曾覆盖目标 API pytest、Ruff、mypy、前端 Vitest、lint/typecheck/build 和路由冒烟。由于实现持续演进，这些历史数量不代表当前基线；合并前按[测试指南](../development/testing.md)、发布前按[发布验收](../operations/release-validation.md)重新执行。

## V0 基础闭环

V0 历史上按 M0-M12 推进，形成 `v0.13.0` 小资金实盘准备态，覆盖：

- 工程、认证、市场主数据、行情、自选股和新闻。
- 策略、信号、回测、组合、风控和模拟订单。
- 复盘、收益归因、生产部署基线和券商安全门。

“小资金实盘准备态”仅表示具备 L2 安全基础，不表示真实券商或自动实盘已开放。版本明细见[里程碑档案](../archive/v0-v1-milestones.md)。

## 记录规则

- 只追加已经完成且有实现或验证证据的阶段。
- 验证记录写命令类别、结果、日期和残余风险，不把历史测试数量当作当前承诺。
- 设计原因写入稳定设计或档案；操作步骤写入运行手册。
- 当前分支和未提交工作只写入[当前状态](status.md)。
