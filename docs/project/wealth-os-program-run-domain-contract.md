# ProgramRun 领域契约

类型：架构决策记录
状态：ACCEPTED
日期：2026-08-12
作用范围：当前 `ProgramRun` 纯领域对象与 schema
关联需求：TASK-03、TASK-04、TASK-07、TASK-09、TASK-10、TASK-12

## 决策摘要

WealthOS 使用独立 `ProgramRun` 聚合保存程序、模型、AI 和连接器的统一运行证据，状态
固定为 `QUEUED / RUNNING / SUCCEEDED / FAILED / CANCELLED`。具体 DataRun、ResearchRun、
BacktestRun 等领域运行继续持有自身输入语义、质量状态和业务结果，通过稳定
`domain_run_ref` 与 ProgramRun 关联，不直接合表或改名。

ProgramRun 成功只证明冻结的执行契约完成且必需产物完整，不表示关联 Task 完成、业务
对象获批、研究结论有效、模型被采用或数据已发布。

本 ADR 最初冻结纯领域对象与 Pydantic schema。S04 已复用这些规则增加独立的风险运行
聚合存储、迁移、repository 和提交/查询 API，详见[宿主执行规格](wealth-os-execution-specification.md)。
没有 Worker 双写或旧状态兼容字段；旧运行的一次性迁移仍单独决策。

S08 补充：attempt 可保存宿主 `retry_not_before`；活动运行可在旧 lease 过期且宿主确认回收后，
通过新 lease 接管同一 attempt 的持久结果接收。新 lease 不改变 attempt 编号、初始开始时间或冻结规格，
也不是算法续算。自动重跑追加 attempt，终态重试仍创建新 run；终态展示投影以独立版本修复，
不更新领域终态或 `lock_version`。具体政策与存储恢复见[恢复契约](wealth-os-run-recovery.md)。

## 背景与问题

当前运行证据分散在多组对象中：

- JobRun/JobStep 有幂等 key、queue、progress、attempt 和 Celery 标识，但输入快照较弱；
- DataRun/DataTaskRun/DataExecutionAttempt 有冻结定义、输入、checkpoint、lease、质量阻断
  和完整恢复语义；
- ResearchRun/BacktestRun 有环境 hash、结果 hash、artifact 和领域质量/评审；
- WorkflowRun 同时包含用户事项、人工确认、业务状态和结果写入，不是程序运行事实。

直接选择其中一个作为通用 owner 会丢失其它领域的合法细节，或把业务批准与程序成功
混在一起。因此目标对象只统一跨模块证据，并显式保留领域运行引用。

## 事实边界

| ProgramRun 持有 | 领域 run / 其它 owner 持有 |
| --- | --- |
| runner type/name/version | 策略、模型、连接器、数据定义的完整配置 |
| `domain_run_ref`、可选 `task_id` | 领域 run 结果、Task 状态与下一动作 |
| 冻结 input snapshot refs | 输入对象内容、最新 head 和业务可用性 |
| configuration/environment hash 与 fingerprint | 配置正文、代码仓、环境制品和凭据 |
| queue、attempt、hashed lease、heartbeat | Worker/outbox 的内部投递锁和原始 lease token |
| 五态、progress、logs、findings | 领域阶段、质量问题和业务评审状态 |
| artifact refs、checkpoint、failure、cancel request | 产物正文与对象存储事实 |
| correlation ID、automation plan ref、retry lineage | AutomationPlan 自身生命周期和调度政策 |

InputSnapshotRef 必须包含 owner、type、id、version 与小写 SHA-256；不允许用“最新”指针
冒充冻结输入。ArtifactReference 和 Checkpoint 同样只保存稳定 URI/hash，不复制正文。
Lease 只保存 token hash，原始 token 不进入领域对象、schema、日志或 artifact metadata。

## 确定性与幂等创建

ProgramRun fingerprint 由以下 canonical JSON 计算 SHA-256：

- runner type/name/version；
- `domain_run_ref`；
- 按请求顺序冻结的全部输入快照；
- configuration hash；
- environment hash。

幂等身份是 `(idempotency_namespace, idempotency_key)`。repository 应先按该身份查找当前
ProgramRun，再调用同一 resolver：身份和 fingerprint 均相同则返回原对象；相同身份但
fingerprint 不同必须失败关闭，不能静默复用、覆盖或创建第二个事实。实际唯一约束与
并发事务由后续持久化切片实现。

## 状态与 attempt

| 当前状态 | 允许目标 |
| --- | --- |
| `QUEUED` | `RUNNING`、`FAILED`、`CANCELLED` |
| `RUNNING` | `SUCCEEDED`、`FAILED`、`CANCELLED` |
| `SUCCEEDED` | 无 |
| `FAILED` | 无 |
| `CANCELLED` | 无 |

每个 ProgramRun 创建时包含 attempt 1。领取 attempt 时记录 queue、worker ref、hashed
lease 与开始时间，并把 ProgramRun 进入 `RUNNING`。单次 retryable failure 且仍有预算时：

1. 原 attempt 以 `FAILED` 终结并冻结 failure；
2. 同一 ProgramRun 追加连续编号的 `QUEUED` attempt；
3. ProgramRun 保持 `RUNNING`，不会伪造新的运行事实或回拨终态。

非 retryable failure、放弃自动重试或预算耗尽时，ProgramRun 进入终态 `FAILED`。若用户
或恢复策略需要再次执行，必须创建具有新 run ID、新 idempotency key、相同 fingerprint
和 `retry_of_run_id` 的新 ProgramRun；原终态不可修改。

领域 run 的 `quality_blocked`、`waiting_quota`、`publishing`、lease expired 等细状态不
加入五态枚举。它们保留在领域对象、phase、finding 或 failure category/code 中，并在
一次性迁移契约建立明确投影。

## 取消竞争与并发

取消分为“记录意图”和“Worker 确认终止”两步：

- `request_cancel` 保存 request ID、actor、中文原因和时间，但不增加第六个状态；
- 取消请求存在后，不再允许领取 attempt、标记成功或记录普通失败；
- Worker 停止后调用 `cancel`，当前 attempt 与 ProgramRun 同时进入 `CANCELLED`；
- 成功先提交时，晚到的取消请求因终态被拒绝；取消先提交时，成功命令被拒绝。

所有写命令携带 `expected_version`。领域对象先检查 lock version，再执行转换并递增；
repository 必须使用 compare-and-swap/乐观锁提交。相同 cancel request ID 的重复请求返回
原对象，内容冲突必须失败关闭。

## 进度、证据与成功门槛

- progress 为 0..100，活动运行不得倒退，只有 `SUCCEEDED` 可以为 100；
- log sequence 从 1 连续递增，finding/artifact ID 唯一；
- checkpoint sequence 连续，后继必须引用前一 content hash；
- artifact 必须有 scheme、media type、size、content hash 与 verified 标识；
- 成功前，`required_artifact_kinds` 中每一类都必须至少存在一个 verified artifact；
- 时间、attempt、failure 和当前五态必须前后自洽，全部值对象不可变。

Finding severity 不自动决定五态，ProgramRun failure 也不等于数据质量失败或业务拒绝。
业务 owner 只能读取 ProgramRun 证据，再由自己的 command 决定业务状态。

## Schema 与接口边界

`ProgramRunRead` 逐项投影领域对象并禁止额外字段。`ProgramRunCreateCommand` 只接受冻结
执行请求并复用领域幂等 resolver，不允许调用方提交 status、progress、artifact、Task
状态或业务结果。

本制品没有路由，schema 不进入 OpenAPI；`/tasks` 仍未上线。权限、资源授权、持久化
唯一约束、Worker 事务和 API 幂等响应按[开发计划](wealth-os-development-plan.md)在执行基座及周期运行轮次设计实现；当前契约只固定领域判定。

## 验证与拒绝条件

定向测试覆盖：

- Task/业务状态缺席与五态终态边界；
- 相同 fingerprint 幂等复用和 fingerprint 冲突；
- queue/hashed lease、进度、日志、finding、checkpoint；
- retryable attempt 追加、重试预算和不可重试失败；
- 取消先赢/成功先赢、过期 lock version；
- 必需产物完整后成功；
- 失败终态创建新恢复 run；
- schema 额外字段、原始 lease token 和未版本化输入拒绝。

以下变化必须拒绝并重新设计，而不是添加兼容字段：把 Task 状态或业务批准写入 ProgramRun；
把领域 run 的全部细状态并入通用枚举；原地重开终态；没有版本/hash 的输入；保存原始
lease token；相同幂等身份覆盖不同 fingerprint。

## 回滚

本制品没有数据库、路由、Worker 或外部状态。可删除纯领域模块、schema、测试和本 ADR
回滚；既有 Job/Data/Research/Workflow 事实不受影响。回滚不授权恢复旧 Workflow 产品面，
也不改变一次性迁移契约对合法历史事实的迁移责任。
