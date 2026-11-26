# Task/ProgramRun 任务详情读模型

类型：架构决策与查询契约
状态：ACCEPTED
作用范围：当前 Task/ProgramRun 普通详情纯读模型
最后核验：2026-08-12
计划引用更新：2026-09-12

## 结论

任务详情直接组合一个可见 `Task` 及其关联 `ProgramRun`，不读取旧 Workflow/Job/Data/Research
表，不复制业务结果，也不把程序成功等同于 Task 完成。`apps/api/app/application/task_detail.py`
提供纯应用层投影，`apps/api/app/schemas/task_detail.py` 提供未来 HTTP 层可复用的 path/响应
schema；本卡仍不创建数据库、repository、API router 或 `/tasks` 页面。

## 普通详情分区

详情固定分为：

1. Task 摘要：标题、说明、owner、priority、独立 `task_status`、截止/提醒和来源引用；
2. 自然业务对象：owner/type/id/version 与已有 canonical href，详情不复制对象结论或状态；
3. 等待原因与恢复摘要：等待 kind/code/owner/time 独立于运行失败；
4. Task 时间线：按 `occurred_at DESC, event_id ASC` 稳定展示，保留前后 Task 状态；
5. ProgramRun：按 `updated_at DESC, run_id ASC` 展示每次运行，不折叠同一 Task 的多次运行；
6. 运行证据：冻结输入、产物、findings、最多五条最新日志摘要及最近失败原因；
7. 动作摘要：站内导航可保留 target，命令、确认和运行恢复仅返回无 target 摘要。

Task 与 ProgramRun 继续使用 `task_status`、`program_run_status` 两个独立字段。ProgramRun
成功只说明程序执行成功；Task 是否完成仍由 Task 自身时间线和状态机决定。

## 权限与存在性

- 详情查询必须从认证上下文注入 `actor_ref`；path schema 不接受客户端自报 actor。
- Task 必须通过 `TaskAccessPolicy` 的 `VIEW` 判断。Task 不存在、ID 不匹配和无权查看统一抛出
  `TaskDetailNotFoundError`，避免通过错误类型探测对象是否存在。
- 只有 Task 通过门禁后才组合 `task_id` 相同的 ProgramRun；run owner 身份不能绕过 Task 详情权限。
- 不相关运行会被忽略，重复 ProgramRun ID 会让整个投影失败关闭，不能返回部分可信详情。

统一列表允许 run owner 在 Task 不可见时看到已脱敏的自己运行；普通详情以 Task 为根，因此
使用更严格的 Task `VIEW` 门禁。两种行为服务于不同查询边界，并不互相扩大权限。

## 证据解析与降级

领域对象保存稳定输入/产物引用，但“存在引用”不等于“当前 actor 可以读到目标证据”。调用方必须
通过 `TaskDetailEvidenceAccess` 显式登记每项引用为：

- `complete`：引用已解析、证据可读且产物完整性验证通过；
- `missing`：引用无法解析、必需产物未登记，或产物未通过完整性验证；
- `restricted`：证据存在，但当前 actor 无权读取。

未登记的解析结果默认 `missing`。受限输入清空 owner/type/id/version/hash；受限产物清空 ID、URI、
media type、size、时间和 hash。缺失产物同样不返回 URI/hash；缺失输入可以保留原始稳定引用用于
定位恢复，但不返回 content hash。finding 只公开证据数量和聚合状态，不公开其受限引用列表。

ProgramRun 汇总状态优先显示 `restricted`，其次 `missing`，全部可读才是 `complete`，并同时给出
缺失与受限数量。该汇总只是证据可读性，不是 ProgramRun 或 Task 生命周期状态。

## 普通详情与高级详情边界

普通详情不输出 runner name/type/version、domain run ref、AutomationPlan ref、queue、lease/worker、
configuration/environment hash、fingerprint、idempotency key、correlation ID、checkpoint payload、
lock version 或内部 attempt 失败栈。用户仍能看到 ProgramRun ID、状态、进度、attempt 次数、输入
快照、用户可理解的产物/finding/日志摘要和失败原因。

上述内部运行信息由高级详情单独提供，并继续受更严格权限控制；不得通过 schema extra、
旧 Workflow 字段或通用字典旁路泄露。

## 动作边界

Task 的 `NAVIGATE` 动作可以保留领域中已经存在的站内绝对路径。Task command、确认请求、外部
交接以及 ProgramRun 的取消/恢复都只返回 `availability=summary_only`、`target=None`。普通详情不根据
状态猜测可执行命令，也不创建尚未存在的 `/tasks` 深链。

权限、幂等、审计、compare-and-swap 和实际命令 endpoint 按[开发计划](wealth-os-development-plan.md)在对应轮次设计实现。在此之前，摘要不能被
前端当作可执行授权。

## 验证与非目标

`apps/api/tests/test_task_detail_read_model.py` 覆盖 Task 无运行、同一 Task 单/多运行、稳定时间线、
自然业务链接、等待人工、程序失败、输入/产物/finding/日志、缺失/受限证据脱敏、Task 权限失败
关闭、重复运行 ID、schema extra 和旧 Workflow 兼容面不可达。

本卡不持久化 Task/ProgramRun、不建立详情 API/页面、不读取旧运行表、不实现高级详情或命令，
也不把纯内存 read model 误称为任务管理产品已上线。高级详情契约单独存在；持久化与
真实数据回填仍须后续原子切片交付。
