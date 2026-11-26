# Task/ProgramRun 高级运行详情读模型

类型：架构决策与查询契约
状态：ACCEPTED
作用范围：当前 Task/ProgramRun 高级诊断纯读模型
最后核验：2026-08-12
计划引用更新：2026-09-12

## 结论

高级详情是独立于普通详情的 ProgramRun 诊断投影，只向同时拥有 Task `VIEW` 与
`VIEW_ADVANCED` 权限的 actor 开放。`apps/api/app/application/task_advanced_detail.py` 直接组合
目标 Task/ProgramRun，`apps/api/app/schemas/task_advanced_detail.py` 固定未来 HTTP path/响应
契约；本卡不创建数据库、repository、API router、页面或旧 Workflow 兼容面。

## 独立权限

`TaskPermission` 新增 `VIEW_ADVANCED`：

- Task owner 延续既有领域规则，隐式拥有所有 Task 权限；
- 其它 actor 必须同时显式获得 `VIEW` 与 `VIEW_ADVANCED`，只有其中一项均不能查看；
- run owner、普通列表可见性、Task 编辑/转换权限和 UI 分组都不能推导高级权限；
- Task 不存在、ID 不匹配、无普通权限或无高级权限统一返回“任务不存在或高级详情不可见”，
  避免通过错误差异探测 Task 或诊断数据是否存在；
- HTTP path schema 只接受 `task_id`，actor 必须由认证上下文注入。

只有 Task 权限门禁通过后才组合 `task_id` 相同的 ProgramRun。不相关运行被忽略，重复 run ID
使整个投影失败关闭；高级运行按 `updated_at DESC, run_id ASC` 稳定排列。

## 高级诊断字段

每个 ProgramRun 高级分区包含：

- 独立 `program_run_status` 与稳定 run ID；
- runner type/name/version 和可选 domain run ref；
- AutomationPlan 解析状态与按权限脱敏的稳定引用；
- queue name/priority/scheduled time；
- 按 number 升序的所有 attempt、时间、是否登记 lease 及脱敏失败分类；
- configuration/environment hash、确定性 fingerprint；
- idempotency namespace/key、correlation ID、retry-of run ID；
- checkpoint sequence、链 hash 和提交时间；
- 输入快照数量、必需产物 kind、lock version 与快照更新时间。

Task 使用 `task_status`，ProgramRun 使用 `program_run_status`，attempt 使用自己的 status；
AutomationPlan 的 complete/missing/restricted 只是引用可读性，任何字段都不得驱动其它生命周期。

## AutomationPlan 降级

当前尚无 AutomationPlan 聚合，因此调用方通过 `TaskAdvancedReferenceAccess` 显式登记解析结果：

- `not_configured`：ProgramRun 没有 plan ref；
- `complete`：引用已解析且当前 actor 可读；
- `missing`：引用存在但目标无法解析，保留稳定 ref 供诊断；
- `restricted`：目标存在但 actor 无权读取，清空 ref。

未登记的非空引用默认 `missing`，不能把一个字符串 ref 冒充已存在的 AutomationPlan。未来建立
AutomationPlan 聚合时，应让 resolver 提供真实资源授权结果，不改变本投影的失败关闭语义。

## 脱敏边界

高级不等于无限制原始数据访问。响应明确不包含：

- `Lease.worker_ref`、`Lease.token_hash` 或任何原始 token/credential；
- `InputSnapshotRef` 的 owner/type/id/version/content hash，只返回数量；
- checkpoint `payload_ref`，只公开校验链；
- attempt failure summary、堆栈、主机地址或原始内部错误；
- 产物 URI、日志正文、finding 证据引用；这些仍由普通详情按证据访问结果投影；
- 旧 Workflow ID、状态、详情、导出字段或 alias。

`lease_recorded` 只说明 attempt 是否曾登记 lease，不能用来领取、续租或取消运行。失败诊断只公开
category、code、retryable 和时间；用户可理解的摘要继续由普通详情提供。

## 普通详情隔离

`TaskDetailRead` 不嵌套或引用任何高级 schema。新增高级字段不能通过通用 dictionary、schema
extra、共享 mixin 或序列化旁路进入普通响应。测试会同时序列化普通与高级详情，证明 runner、
AutomationPlan、domain ref、idempotency key 和 fingerprint 只存在于高级响应。

普通详情负责“发生什么、影响什么、下一步是什么”；高级详情负责“由哪个版本的 runner、输入
环境与内部执行身份产生”。两者共享 Task/ProgramRun 事实，但权限和响应结构独立。

## 验证与非目标

`apps/api/tests/test_task_advanced_detail_read_model.py` 覆盖 owner/显式高级权限、run owner 不绕过、
普通响应零泄露、单/多 attempt、queue、checkpoint、AutomationPlan 四态、稳定排序、重复 ID、
schema extra、敏感 lease/input/error 脱敏和旧 Workflow surface 不可达。

本卡不建立 AutomationPlan 实体、不读取旧表、不持久化权限、不实现诊断 API/UI，也不提供取消、
重试或确认命令。命令权限、幂等、审计和并发按[开发计划](wealth-os-development-plan.md)在对应轮次实现；高级
详情中的内部 ID 与 lock version 只是只读诊断，不构成调用授权。
