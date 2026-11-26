# Task/ProgramRun 统一列表读模型

类型：架构决策与查询契约
状态：ACCEPTED
作用范围：当前 Task/ProgramRun 统一列表纯读模型
最后核验：2026-08-12
计划引用更新：2026-09-12

## 结论

任务列表直接投影目标 `Task` 与 `ProgramRun`，不读取 WorkflowRun、JobRun 或迁移快照，
也不创建旧状态兼容字段。`apps/api/app/application/task_list.py` 提供纯应用层 keyset 查询，
`apps/api/app/schemas/task_list.py` 提供未来 HTTP 层可复用的查询/响应 schema；本卡不创建
数据库、repository、API router 或 `/tasks` 页面。

## 七类视图

| 视图 | Task 来源 | ProgramRun 来源 | 列表语义 |
| --- | --- | --- | --- |
| `pending` | `OPEN / IN_REVIEW` | 无 | 用户可继续推进的事项 |
| `running` | 无 | `QUEUED / RUNNING` | 已排队或正在执行的程序运行 |
| `waiting_human` | `WAITING_HUMAN` | 无 | 明确等待用户输入或外部手工交接 |
| `blocked` | `BLOCKED` | 无 | 数据、业务、程序或权限依赖阻断 |
| `failed` | 无 | `FAILED` | 程序运行失败 |
| `completed` | `COMPLETED` | `SUCCEEDED` | 已办结事项与成功运行，仍保留来源类型和独立状态字段 |
| `cancelled` | `CANCELLED` | `CANCELLED` | 已取消事项与运行，仍保留来源类型和独立状态字段 |

视图只是只读分组，不能回写领域状态。每个列表项只能携带 `task_status` 或
`program_run_status` 之一；即使两个来源具有同名 `CANCELLED`，也不会合成一个状态类型。

## 列表项

列表项固定包含：

- 稳定 `item_key`、来源类型与来源 ID；
- 当前 view，以及分层的 Task/ProgramRun 原始状态；
- 标题、owner、可选关联 Task/domain source ref；
- 可见时的业务对象 owner/type/id/version/href；
- Task priority 或 ProgramRun progress；
- 状态摘要、恢复动作摘要、证据状态与更新时间。

同一个 Task 可以关联多个 ProgramRun。列表以 `program-run:<run_id>` 分别展示每次运行，
不得只保留“最近一次”或把运行折叠进 Task；Task 自身使用 `task:<task_id>`。

ProgramRun 的取消/恢复只生成 `PROGRAM_RUN_COMMAND` 摘要，`target=None`，避免提前创建
不存在的 `/tasks` 深链或未授权命令。实际权限、幂等和并发命令按[开发计划](wealth-os-development-plan.md)在对应轮次设计实现。Task
继续投影自身已经声明的下一动作/恢复动作，不从 UI 分组推断动作。

## 权限与信息泄露边界

- Task 只有在 `TaskAccessPolicy` 对 actor 允许 `VIEW` 时进入列表；owner 的隐式权限仍由
  Task 领域契约判断。
- ProgramRun 只有 actor 是 run owner，或 actor 可查看其关联 Task 时进入列表。
- `owner_ref` query 是可见结果上的进一步过滤，不能扩大 actor 权限。
- actor 自己拥有 ProgramRun、但无权查看关联 Task 时，运行仍可见；标题不包含 Task
  文案，业务对象链接为空，`evidence_state=restricted`。
- `task_id` 无法解析时使用 `evidence_state=missing`，不猜测业务 href；缺失/受限证据
  仍不会让不可见 ProgramRun 越过上述 owner/Task 权限门禁。

HTTP query schema 不接受 `actor_ref` 字段；未来 router 必须从认证上下文调用
`to_application_query(actor_ref=...)`，防止客户端自报身份。

## 排序与游标

所有视图按 `updated_at DESC, item_key ASC` 排序。游标保存版本、查询范围 hash、最后一项
更新时间和 item key；范围 hash 绑定 actor、view 与 owner filter。游标跨 actor、跨 view、
跨 owner filter 使用，或 Base64/JSON/时间/版本损坏时均失败关闭。

分页读取 `limit + 1` 项决定 `has_more`，只有确有下一页时返回 `next_cursor`。相同时间戳
依靠稳定 item key 排序，翻页不重复、不遗漏；游标不包含业务对象或运行证据正文。

## 证据和异常

目标 Task 构造时已经强制业务对象链接与状态上下文完整，因此列表标记 `complete`。
ProgramRun 必须有冻结输入，但 `task_id` 在领域契约中可选；列表无法解析关联 Task 时不会
把 domain run ref 伪装为业务链接，而是显式显示 `missing`。关联 Task 存在但 actor 无权
查看时显示 `restricted`，两者都不泄露 Task 标题、业务 ID 或 href。

未知 view、无效 limit、重复 Task/ProgramRun ID、来源状态层混用和游标漂移都抛出明确
异常，不返回部分可信结果。

## 验证与边界

`apps/api/tests/test_task_list_read_model.py` 覆盖：

- 七类视图和 Task/ProgramRun 状态分层；
- 同一 Task 的多个 ProgramRun 不折叠；
- owner、显式 `VIEW` 和关联运行权限；
- 相同时间戳下的稳定分页与游标范围隔离；
- 缺失/受限关联不泄露业务链接；
- 恢复摘要、空态、schema 负向输入和旧 Workflow surface 不可达。

本卡不持久化 Task/ProgramRun、不查询旧 Job/Data/Research 表、不暴露 API、不创建页面，
也不把纯内存查询误称为产品任务列表已上线。普通详情读模型在本列表契约之上组合单项详情，目标
repository、API 与真实数据回填按[开发计划](wealth-os-development-plan.md)在对应轮次交付。
