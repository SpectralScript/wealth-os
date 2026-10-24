# WealthOS 重试与中断恢复

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：当前宿主契约与验收证据
状态：OS-P01-S08 已完成
核验日期：2026-10-24

本轮承接 [S07 结果保存与有界访问](wealth-os-result-storage.md)、原始固定样本、
[ProgramRun 领域契约](wealth-os-program-run-domain-contract.md)和既有平台 Worker。
源码、实际 wheel、固定字节与测试结果见 [S08 机器证据](wealth-os-run-recovery-evidence.json)。
依赖仍为 `wealth-quant==0.1.0a6`；候选 `0.2.0` 只在已固定容器环境中执行。

## 前置核对与职责

开工时分支为 `feat/wealth-quant-integration`，HEAD 为
`f723bade2607c464e4944a7b5c11e0b829c1db8c`。工作树已包含 S01—S07 未提交实现，原样承接。
S07 记录的源码与固定样本摘要在修改前均匹配；实际重新计算两个 wheel 的 SHA-256：

| 制品 | 实际 SHA-256 |
| --- | --- |
| 当前 a6 wheel | `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 候选 0.2.0 wheel | `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |

候选执行环境仍为
`sha256:f0c9367137c7640db15d7729a51d093987e3b263384dd5bfb79a13307acf381f`。
新增冻结执行政策后，新请求的配置身份为
`sha256:8695e7c904858a4d953c0f2de1b72f49540a8bc6c33644ad31a7a4c0b82dcede`。
S07 固定样本继续使用原配置身份和原始字节，不升级快照或覆写前置证据。

WealthOS 拥有派发、租约、硬回收、重试预算、接收凭据、权限、审计与展示投影。
WealthQuant 公共 ArtifactStore/reader 继续唯一拥有技术内容、manifest 与完整性校验。
本轮没有新增 Gateway、算法、技术 writer、Worker 服务或第六种运行状态。

## 三种恢复动作

| 动作 | 身份与结果 | 前提 |
| --- | --- | --- |
| 关联已保存结果 | 保留 run、当前 attempt、原引用和字节，替换过期 lease 后验真接收 | 已确认旧容器回收，凭据归属正确，公共 reader 校验通过 |
| 自动重新执行 | 同一活动 run 追加新 attempt；固定输入、配置、环境和 fingerprint 不变 | 无可恢复制品、确认退出、失败可重试且仍有预算 |
| 本人终态重试 | 新 run、新幂等键、attempt 从 1 开始；`retry_of_run_id` 指向原运行 | 原运行为取消终态，或允许重试的失败终态；原终态保持不变 |

这里没有算法续算。风险样本没有验收 checkpoint/resume 公共能力；所有重新执行均从固定输入开始。
新 attempt 的排队事件与 `retry_not_before` 属于宿主执行事实，不改变冻结 `QueueSpec`。

## 固定预算与错误处置

新配置的 `execution_policy` 随环境冻结：`max_attempts=2`（包含第一次执行），退避 5 秒，
自动重试白名单为 `worker_lease_expired`、`execution_timeout`、`capacity_unavailable`。
过期持久运行最多接管读取 2 次，独立于算法 attempt 数量。历史无此政策的运行保留原 `max_attempts=1`；
读取接管默认上限为 2，不追加历史计算预算。

| 故障 | 本轮处置 |
| --- | --- |
| broker 发送失败 | 发件箱保持待派发，由既有维护任务重投 |
| 发送后记账前退出、重复消息 | 允许重复投递；attempt 认领 CAS 和有效 lease 只允许一名执行者 |
| 旧 attempt 的发送确认迟到 | 按 `attempt_number` 条件记账，不覆盖新 attempt 的退避时间 |
| 无持久结果的 Worker 丢失 | 确认清理后记录失败并在预算内追加 attempt；到期后派发 |
| 超时或暂时无并发槽位 | 有可信退出/回收回执后按白名单、预算和退避处理；未启动本次容器时记录零执行回执 |
| 输入错误、环境不匹配、内存/进程/输出超限 | 失败关闭，不按原输入自动重试 |
| 有凭据但归属不符、制品/manifest 缺失或损坏 | `artifact_invalid`，拒绝关联和自动重算；保留目录供管理员核验 |
| store 有对象但没有有效凭据 | 同上；不扫描或重建技术 manifest，不推测归属 |
| 受管运行目录/store 尚未写入且没有已登记引用 | 明确作为无持久结果，按预算重跑 |
| reader 环境暂不可用 | 保留活动运行至 lease 到期，最多 2 次接管读取；随后 `recovery_unavailable` 失败关闭，可本人新建重试 |
| 无法确认旧容器退出 | 保留活动状态；不接收成功、不重跑、不伪造取消完成，维护任务继续尝试清理 |
| 结果接收或投影事务失败 | 状态、引用、投影和接收审计一起回滚；下一次接管重新验真，受同一读取上限约束 |
| 已成功运行的展示投影缺失 | 本人调用修复入口，以原引用经公共 reader 重建投影；不重开终态 |

等待自动重试时，run 保持 `RUNNING`，当前 attempt 为 `QUEUED`，lease 为空。
认领与派发均检查 `retry_not_before`；取消该等待无需启动容器，可直接进入取消终态。
页面不得把这个组合显示为“算法仍在运行”，也不得把投递次数当作计算 attempt 数量。

## 过期租约与孤儿接收

既有 `wealth_os.program_run.maintain` 维护任务先处理过期 lease，再派发到期请求。
在同表行锁/CAS 下重新确认版本与 lease 过期后，按运行标签清理旧容器；更新 lease 前必须确认退出和回收。
取消请求优先完成取消，不读取或接收孤儿结果。

持久运行通过新随机 token 接管当前 attempt；原 token 失效，只持久化 token hash。
接管计数、lease 和审计先同事务落库，随后释放数据库事务，在受限只读 I/O 容器中验真。
读取期间继续心跳和取消检查；公共 reader 的调用入口仍为唯一 Gateway。

宿主验证 `receipt.json` 的普通文件类型、8192 字节上限及三个字段：`run_id`、
`request_hash`、完整 `reference`。若数据库已登记引用，两份引用必须一致。
随后沿用 S07 的目录权限、容量、文件类型、hash、DTO 字段和资产集合检查。
有效结果只在当前 lease、CAS 和取消检查均通过后，原子提交成功状态、原引用、展示投影与接收审计。

没有凭据的对象保留在原私有目录，运行记录失败；隔离处置是拒绝归属和后续自动计算，不搬运或删除字节。
S07 固定样本 `b3ffc85a-27f8-4cec-ba33-c92712741ed0` 的原内容 hash 为
`sha256:2efb4d3d51a5aeb4b3bcb23509dbd38bcdf4a320756419f8bf0e52a7abe3f91d`，恢复验收必须保持此值。

## 本人 HTTP 命令

统一前缀 `/api/v1`。两项命令正文均仅接受 `{"expected_version": <整数>}`，不接受输入、环境、
owner、路径或新引用。认证与本人权限复用原查询入口；停用用户返回 403，他人/不存在返回 404。

| 接口 | 行为 |
| --- | --- |
| `POST /program-runs/{run_id}/retry` | 必须携带新 `Idempotency-Key`；新建返回 202，相同命令重放返回 200；原 run 不变 |
| `POST /program-runs/{run_id}/restore-result` | 只接受已有长期引用的成功运行，公共 reader 验真后修复投影；已一致时返回 `reused=true` |

运行版本、幂等冲突、不允许的状态/失败返回 409；额外或非法字段返回 422。
修复入口对无效引用返回 410，容量超限返回 413，受控环境不可用返回 503。
持久运行新建重试时若未配置结果存储，返回 503；同键已创建的命令仍可幂等读取原运行。
失败但不可重试的输入/环境/制品问题应修复原因并显式提交新请求，不能绕过检查重开旧运行。

展示投影使用独立 `projection_version` CAS；同一次修复与审计一起提交。
`ProgramRun.lock_version`、终态、完成时间、fingerprint 和技术引用不因投影修复改变。
响应新增 `recovery_attempts`、`projection_version` 和 attempt 的 `retry_not_before`，OpenAPI 与生成类型同步。

## 实现与迁移

- 应用政策：`app/application/program_run_recovery.py`，仅依赖领域与仓储端口。
- 受控组合：`app/infrastructure/program_runs/recovery.py`、`worker.py`、`results.py`。
- 纯领域扩展：`ProgramAttempt.retry_not_before`、`ProgramRun.reclaim_expired_attempt`。
- 迁移 `20261024_0131_program_run_recovery.py` 在同一 `program_runs` 表增加
  `attempt_number`、`recovery_attempts` 和 `projection_version`；没有第二套运行表或制品 registry。

迁移只在临时 SQLite 和专用 PostgreSQL 验证，未应用到正在使用的开发库或生产库。
`PROGRAM_RUN_DISPATCH_ENABLED` 默认仍关闭，长期存储仍需显式配置；不以本轮证据代替发布装配。

## 验证与未验证边界

可重跑入口：

```bash
cd apps/api
.venv/bin/python -m pytest tests/test_program_run_recovery.py tests/test_program_run_execution.py \
  tests/test_program_run_worker.py tests/test_program_run_results.py \
  tests/test_program_run_isolation.py tests/test_program_run_domain_contract.py -o addopts='' -q
```

真实队列探针从仓库根目录执行，`--broker-url` 必须指向独立空白测试 Redis：

```bash
apps/api/.venv/bin/python scripts/probe_program_run_recovery.py \
  --broker-url redis://127.0.0.1:56388/0 --output /tmp/wealth-os-s08-worker.json
```

探针创建临时数据库、API、Beat 和现有平台 Worker，复制 S07 原始字节并种入对应的过期执行窗口。
证明原引用恢复只接收一次且不调用计算、内存样本第二个 attempt 成功、投影修复保持终态、
本人终态重试幂等，以及重复投递不增加接收记录。探针退出时关闭自身进程并清理临时目录。
它采用确定的故障窗口注入，没有模拟宿主断电或 Docker daemon 整体崩溃。

本轮验证：SQLite/领域专项 81 项、专用 PostgreSQL 运行专项 65 项通过；完整 API 613 项通过、
1 项既有 M6.15 审计失败，零跳过。Ruff、231 个应用文件的 mypy、OpenAPI、生成类型、消费盘点、
能力处置、事实所有权与状态守卫通过。Web lint/typecheck/build 和 210 项测试通过；
旧标的页异步测试首轮出现 1 次失败，未改测试，单独 9 项和全量 210 项重跑均通过，机器证据保留记录。
完整 policy 仍在 M6.15 相邻工程发布身份漂移处失败，npm audit 仍因到期登记与计数不可用阻断。

最终测试报告与摘要以机器证据为准。历史 M6.15 相邻工程发布身份漂移、
npm audit 到期登记均不通过修改旧证据或延长登记消除。
本轮没有 UI 变更；只同步生成类型，不包含 Chrome 页面验收。
Linux amd64、多主机/共享存储/多 daemon、真实宿主断电、长期备份恢复和吞吐容量仍需对应发布轮次取证。

## 外部缺口与 S09 精确输入

本轮未发现阻断恢复闭环的 WealthQuant 算法或技术读写缺口，继续消费已验收的公共 ArtifactStore。
算法 checkpoint/resume 未验收，后续确需时须由库提供版本化公共契约与黄金样本；不阻断当前从头重跑。
S01 的 G01 独立发布证明仍阻断 **S10** 依赖切换，其它领域缺口继续按消费清单标注的轮次处理。

下一可开始轮次为 **OS-P01-S09 基本运行控制台**：

1. 输入 S08 机器证据、两个 wheel/hash、当前环境目录、S07 固定字节与新增迁移；先核对工作树与源码摘要。
2. 复用现有提交、环境目录、本人详情、取消、有界结果读取、终态重试和投影修复接口。
   本轮尚无持久化作业列表 API；S09 应在同一 ProgramRun 仓储上补本人分页列表并接真实页面。
3. 显示 run/attempt 状态、等待退避、排队/执行时间、脱敏宿主事件、环境/输入身份、原结果引用与重试链。
   原始 token、存储 locator、凭证和宿主路径不得进入页面；没有库进度时不伪造百分比。
4. 取消必须区分请求与确认退出；成功运行的投影修复与失败/取消运行的新建重试分别提供动作。
   按版本与幂等键提交，冲突后重新读取，不做旧运行原地重开。
5. 完整阅读 `docs/development/frontend-ui.md`，复用既有 shadcn/ui；按 `testing.md` 通过 Chrome
   验证提交、退避、成功/失败、取消、新建重试、原引用读取和权限。无需等待完整研究、模型或投资业务。
6. S09 不提前切换默认依赖；S10 仍负责 wheel/lock/镜像原子固定、旧入口处置与完整发布验收。
