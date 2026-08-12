# 旧运行模型一次性迁移契约

类型：架构决策与迁移契约
状态：ACCEPTED
作用范围：当前旧运行事实的一次性迁移规则
最后核验：2026-08-12

## 结论

WorkflowRun、JobRun、DataRun、ResearchRun 不形成运行时兼容层，也不向新对象增加旧
状态字段。迁移只通过 `apps/api/app/domain/run_migration.py` 生成离线计划：有完整证据的
记录映射到 Task/ProgramRun；证据不足的记录明确列出缺口并停止实体化；业务领域 run
只作为 `domain_run_ref` 保留，不复制领域状态或结果。

本卡已删除 Workflow API、service、schema、FastAPI 装配和专属测试。旧 Workflow ORM
与既有 Alembic migration 暂时只承担一次性数据审计和迁移来源职责，没有产品读写入口。
完成目标回填、逐行核验、不可变备份和恢复演练后必须删除该 ORM 与源表，不能转成长期
历史查询或导出功能。

## 对象映射

| 源对象 | 关系 | 目标 | 迁移字段与状态规则 | 最终处置 |
| --- | --- | --- | --- | --- |
| WorkflowRun | 一对一父项；连同人工步骤整体为一对多 | Task | owner、来源、业务对象引用、时间和 `OPEN/IN_REVIEW/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED`；等待态必须有原因。`object_status/result_object_status/result_write_status` 不写入 Task | 已停写；验证迁移后删除源记录、表和 ORM |
| WorkflowTask（人工/手工） | 一对一 | 父 Task 的 child Task | `PENDING -> OPEN`、`IN_PROGRESS -> IN_REVIEW`，等待/阻塞/完成/取消同层映射；actor、时间和可证明 evidence 进入时间线 | 验证迁移后删除 |
| WorkflowTask（自动） | 引用已有运行 | 已由 JobRun/DataRun 产生的 ProgramRun | 只有稳定 execution ref 才建立关系；没有执行引用时登记迁移异常，绝不根据 Workflow 状态生成 ProgramRun | 验证迁移后删除 |
| WorkflowApproval | 一对一 | Confirmation（目标契约建立后） | question、requester、approver、decision、conditions、时间；批准不直接改变业务对象 | 当前只读审计，后续验证迁移后删除 |
| WorkflowAuditEvent | 一对多 | Task timeline 或受保护迁移证据 | actor、action、message、details、occurred_at；缺失连续序列时保留异常，不补造事件 | 验证迁移后删除 |
| JobRun | 一对一 | ProgramRun | owner、runner、queue、幂等身份、输入版本/hash、配置/环境 hash、progress、attempt、error、时间；`timed_out -> FAILED + TIMEOUT` | Worker 与读路径原子切换后删除 Job API/service/model/table |
| JobStep | 多对一 | ProgramRun attempt/log/progress | 只有 attempt 编号和时间连续时迁移；step 名称不是 Task | 随 JobRun 切换后删除 |
| DataRun | 一对一 | ProgramRun + `domain_run_ref=data_run:<id>` | queued/running/succeeded/failed/cancelled 映射五态；planning/waiting_quota/validating/publishing 保留为 running 细节；quality_blocked 映射 failed 并保留领域细态 | DataRun 继续拥有数据领域运行结果，不删除 |
| DataTaskRun/Attempt | 多对一 | ProgramRun 证据投影 | DAG、lease、checkpoint、retry、partition 和质量细节仍由 Data owner 持有，只投影公共证据 | 保留当前 durable 执行；后续只替换重复公共层 |
| ResearchRun | 只读引用 | 关联 JobRun 对应的 ProgramRun | `ResearchRun.job_run_id` 关联同一个 ProgramRun；ResearchRun 保存研究结果、质量与评审，绝不再创建第二个 ProgramRun | 作为未来量化/研究领域 run 保留 |

业务结果与运行结果严格分离：例如已完成 WorkflowRun 引用的业务对象仍可能是
`REJECTED`，迁移后 Task 仍是 `COMPLETED`，业务状态继续由原业务 owner 解析。

## 证据完整性

ProgramRun 只有同时具备 runner 名称/版本、至少一个版本化且带 SHA-256 的输入引用、
configuration hash、environment hash 和 idempotency key 才可实体化。旧 JobRun 的
`payload` 或 `input_hash` 不能替代上述任一证据。缺失字段写入迁移报告的
`missing_evidence`，该源记录保持只读并阻断源删除。

Task 的 `WAITING_HUMAN/BLOCKED` 必须有结构化等待原因。缺少原因时可以展示迁移异常，
但不能生成看似可恢复的 Task。

## 禁止的过渡方式

- 不提供 Workflow runtime API、旧详情页、导出 endpoint、redirect、alias 或 read model。
- 不让 source 和 target 同时接收业务写入；切换单位是一套 Worker/command/read release。
- 不直接改名或合并旧表，不用同名字面值推断同一状态层。
- 不从 WorkflowRun 推断程序成功，不从 ResearchRun 再造 ProgramRun，不把质量阻断冒充
  程序崩溃，也不把 approval 当作业务批准。
- 本卡不写数据库、不创建 repository、不创建 `/tasks`，fixture 只验证迁移规则。

## 切换与删除顺序

1. 停止旧 Workflow 写入并删除产品面；本卡已完成。
2. 对每个实际环境只读统计源表、外键、未知状态和证据缺口，生成带 hash 的迁移清单。
3. 创建不可变备份并完成隔离恢复；对完整记录 dry-run，证据不完整时失败关闭。
4. 在维护窗口一次性写入目标对象/关联，逐行核对数量、状态、时间、引用和内容 hash。
5. Job Worker、command 与读路径在同一 release 切到 ProgramRun；不设置双写观察期。
6. 验证无旧调用、无未迁移记录且恢复演练通过后，删除 Workflow/Job 遗留代码与表。
   DataRun、ResearchRun 因继续承担领域结果责任而保留，只移除未来确认重复的公共字段。

本地只读审计发现根目录 SQLite 没有相关运行表，`apps/api/wealth_quant.db` 的 JobRun 和
ResearchRun 均为 0 行；这不能代表其它环境，因此本卡没有删除数据库表、迁移文件或
历史数据。

## 验证样本

`apps/api/tests/fixtures/wealth_os/run_migration/legacy-runs.json` 固定以下案例：

- completed WorkflowRun 与 rejected 业务结果保持分层；
- waiting human WorkflowRun 保留明确等待原因；
- failed JobRun 映射 FAILED ProgramRun；
- cancelled DataRun 映射 CANCELLED 且保留 data domain run；
- 输入版本不完整的 JobRun 不生成伪造快照；
- ResearchRun 引用关联 JobRun 对应的唯一 ProgramRun。

`test_run_migration_contract.py` 同时门禁已退役 Workflow 产品面不能重新出现。
