# ADR-P01-G02-T01：Task 领域契约

类型：架构决策记录
状态：ACCEPTED
日期：2026-08-12
作用范围：`P01-G02-T01`
关联需求：TASK-01、TASK-02、TASK-05、TASK-06、TASK-08、TASK-11、TASK-12

## 决策摘要

WealthOS 使用独立 `Task` 聚合表达“用户需要理解和推进的业务事项”。`Task` 不复用
`WorkflowTask`、`WorkflowRun`、`JobRun` 或数据域 `TaskStatus`，也不保存程序进度、程序
成功/失败或业务批准/拒绝结论。

本 ADR 冻结纯领域对象和 Pydantic schema，不建立数据库迁移、API、双写或旧路径兼容。
现有 Workflow/Job 事实只作为 `P01-G02-T03` 的只读迁移输入，不能反向改变新契约。

## 背景与问题

当前代码存在三组近似名称但不同语义：

- `WorkflowRun` 同时携带业务对象、人工等待、结果写入和流程状态；
- `WorkflowTask` 同时包含人工状态和执行步骤状态；
- 数据域 `TaskStatus` 实际描述 durable Worker 的执行步骤。

若继续复用其中任意对象，`WAITING_HUMAN`、`failed`、业务拒绝和程序失败会进入同一个
状态机，页面也无法给出唯一、正确的下一动作。因此 Task 必须先于持久化和页面建立独立
事实边界。

## 领域边界

| 事实 | Task 持有 | 其它 owner 持有 |
| --- | --- | --- |
| 用户事项 | 标题、说明、owner、优先级、截止/提醒时间 | 无 |
| 来源 | trigger、source ref、reason、correlation ID | 来源对象的完整事实 |
| 业务对象 | 稳定 owner/type/id/version/href 引用 | 业务状态、批准/拒绝、计算结果 |
| 推进 | Task status、唯一下一动作、等待原因、恢复动作 | 无 |
| 关系 | parent/blocker/related/follows Task 引用 | 被引用 Task 的自身事实 |
| 活动 | Task 创建、状态变化、计划修改时间线 | 平台级统一活动投影 |
| 人工确认 | `CONFIRMATION_REQUEST` 动作语义 | 确认请求的独立生命周期与答案 |
| 外部交接 | `EXTERNAL_HANDOFF` 动作和等待语义 | 外部系统事实、手工执行结果 |
| 程序执行 | 仅可作为 trigger/source ref | ProgramRun 状态、进度、日志、产物、finding、attempt |

`COMPLETED` 只表示用户事项已经办结，不表示业务对象获批，也不表示关联程序运行成功。

## 对象契约

`Task` 是 frozen dataclass，包含：

- `task_id`、`title`、`description`；
- `trigger` 与 `business_object` 稳定引用；
- `owner_ref` 与显式 `TaskAccessPolicy`；
- `priority`、`status`、`due_at`、`remind_at`；
- 唯一 `next_action`、结构化 `waiting_reason`、有序 `recovery_actions`；
- `relations` 与不可变 `timeline`；
- `created_at`、`updated_at`。

所有时间必须携带时区。提醒不得晚于截止时间；关系不得重复或指向自身；时间线必须从
`CREATED -> OPEN` 开始并前后连续；当前状态和更新时间必须与最后事件一致。等待或阻塞
必须同时有结构化原因、至少一个恢复动作，且唯一下一动作必须来自恢复动作。终态不得
保留下一动作、等待原因或恢复动作。

## 状态机

| 当前状态 | 允许目标 |
| --- | --- |
| `OPEN` | `IN_REVIEW`、`WAITING_HUMAN`、`BLOCKED`、`COMPLETED`、`CANCELLED` |
| `IN_REVIEW` | `OPEN`、`WAITING_HUMAN`、`BLOCKED`、`COMPLETED`、`CANCELLED` |
| `WAITING_HUMAN` | `OPEN`、`CANCELLED` |
| `BLOCKED` | `OPEN`、`CANCELLED` |
| `COMPLETED` | 无 |
| `CANCELLED` | 无 |

`WAITING_HUMAN` 只接受人工输入或外部手工交接原因；数据依赖、业务依赖、程序失败和
权限问题使用 `BLOCKED`。恢复等待/阻塞事项时显式回到 `OPEN` 并提供新的唯一下一动作，
旧等待上下文不会泄漏到恢复后的快照。终态不得重开；确需再次处理时，由后续应用命令
创建新 Task，并通过 `FOLLOWS` 关系引用原 Task。

## 权限与审计

Task owner 隐式拥有 `VIEW/VIEW_ADVANCED/EDIT/TRANSITION/CANCEL` 全部权限；其它 actor 的
grant 在 `TaskAccessPolicy` 中显式声明并冻结。普通状态变化需要 `TRANSITION`，取消单独需要
`CANCEL`，计划修改需要 `EDIT`；T06 高级运行诊断同时要求 `VIEW` 与 `VIEW_ADVANCED`。领域对象
不接受来自 run owner、前端可见性或列表分组的权限推断。

每个领域命令必须提交 actor、唯一 event ID、带时区时间和中文说明，并向不可变时间线
追加事件。认证、资源级授权、幂等存储和并发版本检查由 `P01-G02-T07` 的应用层实现；
本契约只固定领域判定。

## Schema 与接口边界

`TaskRead` 与嵌套 read schema 逐项投影领域对象，禁止额外字段，避免 ORM 或旧 Workflow
schema 成为公开契约。`TaskTransitionCommand` 在进入领域对象前校验等待/终态上下文，并
调用同一状态机执行权限和转换检查。

本切片没有路由，因此 `/tasks` 仍是 planned 入口；没有表、迁移、repository、后台任务
或旧 API 兼容层。`P01-G02-T02` 将单独冻结 ProgramRun，`T03` 才决定历史映射，不能在
此前让 Task schema 接受旧运行状态。

## 验证与拒绝条件

定向测试覆盖：

- 字段边界以及业务结果/程序状态缺席；
- 正常转换、人工等待、数据阻塞、外部交接和等待恢复；
- 显式权限、取消权限、不可变 grant；
- 终态不可重开或修改；
- 关系、时间、提醒、时间线和 schema 的负向校验。

若未来实现需要把 `queued/running/succeeded/failed`、程序进度或业务批准结果写入 Task，
必须拒绝该变更并改用 ProgramRun 或业务 owner；若需要改变终态恢复原则或事实 owner，
必须新建 ADR，而不是给旧 Workflow 路径增加兼容字段。

## 回滚

本切片没有数据库或外部状态。可通过删除纯领域模块、schema、测试和本 ADR 回滚；既有
Workflow/Job 历史事实不受影响。回滚不会授权恢复已退役的 Workflow 前端或旧 URL。
