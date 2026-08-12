# WealthOS 最终导航注册表

类型：前端路由与导航契约
状态：`P01-G01-T01..T07 DONE`
最后核验：2026-08-12
权威代码：`apps/web/src/components/layout/main-navigation.ts`

## 交付结论

`mainNavigationRegistry` 是最终一级信息架构的唯一 typed registry。它固定十个一级入口的
`key`、中文名称、canonical href、页面类型、所属路径、feature flag、当前可用性、权限、徽标来源、
空态动作及桌面/窄屏行为。`globalNavigationActions` 单独登记 AI 助手，不给 AI 分配页面前缀。

T03 已创建 `/home`、切换认证默认落点并删除 `/dashboard`；T04 删除旧 Workflow 产品面；T05
创建 `/decisions`，把“投资决策”和“复盘”拆成独立入口；T06 把连接入口收敛到
`/settings/connections`，删除 `/brokers` 兼容页，并在全局操作栏实现 AI 按钮与受控抽屉外壳。
T07 让当前侧栏直接消费本注册表，移除市场、证券、学习等过渡一级项；planned 项以可聚焦、可解释、
无 href 的按钮呈现，不另建平行的最终 IA 常量或旧路径解析层。

## 一级入口

| key | 名称 | canonical href | 当前可用性 | 空态动作 | 动作目标 |
| --- | --- | --- | --- | --- | --- |
| `home` | 工作台 | `/home` | `existing` | 开始首次设置 | `/settings/onboarding`（planned） |
| `data` | 数据管理 | `/data` | `existing` | 导入离线文件 | `/data/imports/new`（planned） |
| `research` | 投资研究 | `/research` | `existing` | 创建研究项目 | `/research/projects/new`（planned） |
| `quant` | 量化分析 | `/quant` | `planned/disabled` | 创建量化项目 | `/quant/projects/new`（planned） |
| `portfolio` | 组合管理 | `/portfolio` | `existing` | 导入初始组合 | `/data/imports/new`（planned） |
| `risk` | 风险管理 | `/risk` | `existing` | 检查组合与数据要求 | `/portfolio`（existing） |
| `decisions` | 投资决策 | `/decisions` | `existing` | 查看风险与建议 | `/risk`（existing） |
| `reviews` | 复盘 | `/reviews` | `existing` | 查看等待对账事项 | `/decisions/reconciliation`（planned） |
| `tasks` | 任务管理 | `/tasks` | `planned/disabled` | 查看日常巡检 | `/home`（existing） |
| `settings` | 设置 | `/settings` | `existing` | 开始设置向导 | `/settings/onboarding`（planned） |

`planned` 表示 canonical 页面尚不存在，不得据此生成可点击入口或宣称能力已上线。当前量化分析与
任务管理仍为计划入口。每个计划入口和
计划空态目标都携带 `disabled: true` 与中文 `disabledReason`；当前没有正式 feature flag，字段保持
`null`，不能用一个不存在的开关掩盖路由缺失。

## 权限与徽标

十个入口与 AI action 均要求 `authenticated` 可见性，并通过当前 `(main)` layout 的
`authenticated-layout` 恢复会话。注册表不按 `admin/trader/viewer` 隐藏模块，也不把前端角色数组当作
授权结果；资源读取和动作写入分别声明 `resourceAuthorization: api` 与 `actionAuthorization: api`，
具体 endpoint/use case 继续执行角色、资源所有权、审计和并发检查。

徽标契约只有两种：`none`，或 `server-projection`。工作台、数据、风险、投资决策、任务管理和设置分别
预留 `task-attention-summary`、`data-quality-summary`、`risk-alert-summary`、
`decision-attention-summary`、`task-attention-summary`、`diagnostic-health-summary`；它们全部标记
`planned` 且 authority 为 `server`。在 P01-G02/G03 或对应领域提供权威投影前，导航不得显示这些数字，
更不能从前端列表长度推算。

## 响应式契约

桌面统一使用 `desktop-workspace` + sidebar，承担完整工作流；窄屏统一使用 `narrow-review` +
navigation sheet，表格降级为保留详情入口的摘要列表。每个入口的 `contentOrder`、主动作位置和
`highRiskBehavior` 与[核心页面状态清单](wealth-os-page-state-catalog.md)逐项一致。

窄屏只调整内容顺序，不删除事实或证据。策略采用、Decision 批准、历史修正、风险例外和敏感授权
继续要求完整证据与显式确认；任务完成不能冒充业务批准，复盘不能改写原 Decision。

## 路径解析与退役策略

`resolveMainNavigation()` 只解析十个 canonical 根路径及其子路径。根据 `DEC-20260812-04`，
`/dashboard`、`/workflows`、`/learning`、`/brokers` 等旧路径不进入 registry，也不新增 alias、
redirect、compat page 或 fallback。T03 已物理删除 `/dashboard`；T04 按 `DEC-20260812-05`
物理删除 `/workflows` 页面及其专属前端实现。T05 进一步让 `/orders`、`/performance`、
`/trading/plans`、`/trading/execution`、`/trading/records` 和未知 trading/review workspace 直接 404；
T06 让 `/brokers`、`/settings/brokers`、`/settings/identity` 和 `/settings/accounts` 直接 404；T07
物理删除已确认不进入最终架构的 `/learning` 聚合页。未来运行证据只由 Task/ProgramRun canonical 页面提供。

## 全局 AI

AI 助手登记为 `global-action` + `overlay`：桌面位置为 `global-header`，窄屏触发器为
`global-trigger`，按钮/抽屉外壳当前为 `existing`，且没有 `href`。抽屉只展示当前页面范围、未发送
数据的隐私边界和后续接入说明，不提供输入框或发送动作；上下文选择、Gateway、引用和候选写入仍由
P06-G02/G03 实现，候选只能在显式确认后形成草稿。

## 验证

```bash
npm run test --workspace web -- src/components/layout/main-navigation-registry.test.ts
python3 scripts/verify_wealth_os_url_migration.py
python3 scripts/verify_wealth_os_page_state_catalog.py
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
```

12 项 registry 契约与 18 项壳层测试验证十个入口的顺序、名称、可用性、key/href 唯一、禁用原因、
registry 直接消费、API 权限权威、服务端徽标来源、空态目标、键盘顺序、可见焦点、选中态、面包屑、
桌面快捷键、移动 Sheet 和抽屉焦点归还。全量 Web 57 个文件/287 项测试、lint、typecheck 与 production
build 通过；Chrome `1440×900`、`390×844` 进一步验证 planned 项不跳转、无横向溢出、焦点归还、
`/quant`、`/tasks`、`/learning` 404 且控制台无 warn/error。
