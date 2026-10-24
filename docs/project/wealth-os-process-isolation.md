# 进程隔离与资源控制

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：当前契约与验收证据
状态：OS-P01-S06 已实现；候选验证，正式发布未准入
核验日期：2026-09-23

后续状态：S07 增加计算回收后的受控 I/O 容器，仅挂载当前运行 store，详见[结果保存契约](wealth-os-result-storage.md)；本文保留 S06 计算隔离验收。

## 前置核验

承接 [S05 队列与 Worker](wealth-os-worker-execution.md)。开工分支为 `feat/wealth-quant-integration`，
保留已有未提交工作；S05 机器证据中的全部源码摘要、S02 环境输入和 S03 Gateway 摘要逐项相符，
前置执行/环境测试 57 项通过。

实际 a6 wheel SHA-256 为 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`；
实际候选 0.2.0 为 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`。
候选镜像不可变 ID 为 `sha256:081cdd7966cfb22cb1bfc9820617f8180ef734783f5d651a6e75beb64de6385e`，
Linux arm64 执行环境 ID 继续为 `sha256:f0c9367137c7640db15d7729a51d093987e3b263384dd5bfb79a13307acf381f`。
未改 Gateway、量化算法、wheel、依赖锁或镜像内容；没有量化能力新增缺口。
S05 证据保持历史原样，本轮对执行器、取消和回收的替换由独立 S06 证据记录。

## 唯一执行链与硬边界

现有平台 Worker 的 `wealth_os.program_run.execute` 调用 `DockerSandbox`，容器监督器启动原 `child.py`，
再调用唯一 `WealthQuantGateway.calculate_risk`。不创建新 Worker 服务、量化 HTTP 服务或第二套运行状态。
S05 的原生 `CandidateProcess` 只保留历史探针用途，正式任务没有原生降级分支。

| 边界 | 实际约束 |
| --- | --- |
| 镜像与代码 | 使用固定 image ID；根文件系统只读；仅 `apps/api/app` 以只读挂载；监督器 SHA-256 写入冻结环境配置并在创建前核对 |
| 每运行目录 | 每个容器独立 32 MiB tmpfs `/candidate/storage`，内含 work/logs/artifacts；不挂载其它运行目录、宿主凭证或 Docker socket |
| 身份与网络 | UID/GID 10001；网络 none；移除所有 capabilities；no-new-privileges；使用 Docker 默认 seccomp |
| CPU | cgroup 总配额 1 CPU；每进程 RLIMIT_CPU 软限制 10 秒、硬限制 11 秒；不是跨进程累计 10 秒预算 |
| 内存与进程 | cgroup 内存与 memory-swap 均 256 MiB；pids 上限 32；文件描述符 64 |
| 输出与文件 | 监督器增量读取，输出最多 32768 字节；单文件 RLIMIT_FSIZE 同为 32768 字节；输入最多 4 MiB，覆盖已允许的 Unicode 标识 |
| 执行期限 | 子程序墙钟 60 秒；监督器在读取输入前设 65 秒独立期限；宿主另有超时回收 |
| 并发 | 同一 Docker daemon、固定命名空间只有 2 个原子命名槽位；包括尚未开始和尚未清理的容器，不靠进程内信号量 |
| 回收 | `docker rm -f` 后再确认对象不存在；容器退出销毁 PID namespace 中的全部后代，不能只以 CLI 进程退出为依据 |

候选 catalog 现在只登记已验证的 Linux arm64 容器配置。增加隔离政策及监督器摘要使 profile ID 改变，
旧请求的冻结快照不改写，也不拿 macOS 原生身份在 Linux 执行。历史无 isolation 的 QUEUED 请求若被派发，
明确环境不符；旧 RUNNING 原生运行不能仅凭“没有容器”自动宣称退出，需要对应旧宿主处置。

同一 daemon 多个 Worker 共享两个槽位；多个 daemon 的集群总并发尚未实现。等待槽位时保持心跳，
超过本轮等待预算返回 `capacity_unavailable`。资源值由服务器固定配置提供，HTTP 不接受 Docker 参数或脚本。
Docker daemon 与挂载源码是可信宿主边界，运行期间部署源码须不可变；容器内没有宿主控制接口。

## 取消与退出事实

新增 `POST /api/v1/program-runs/{run_id}/cancel`，复用认证和本人权限。正文为：

```json
{"request_id":"cancel-001","reason":"不再需要本次计算","expected_version":2}
```

版本从本人详情获取。相同请求重放幂等；不同内容、过期版本或不允许的状态返回 409；他人运行 404，停用用户 403。
取消请求写入聚合 `cancel_request`，并单独记录 `program_run.cancel_requested` 审计。

- QUEUED 在同一事务以 CAS 撤回，因未获执行认领可直接 CANCELLED。
- RUNNING 只登记取消请求，仍为 RUNNING，`finished_at` 保持空。下一次宿主心跳发现请求后先终止容器，
  确认退出且回收，才接收 CANCELLED 及完成时间。
- 取消与结果同时到达时，待处理取消优先；不把成功结果写入已取消运行。
- Docker 不可用或不能确认清理时保持未完成；不能以“已发 kill”替代真实退出。
- Worker 丢失后容器监督器仍执行期限；维护任务在租约过期后回收容器并记录 `program_run.process_reaped`。
  扫描后必须原子锁定仍过期的版本，防止刚续租的运行被旧扫描误杀；回收失败不提交终态。

正常结果接收审计保留容器 ID、`exit_confirmed` 和 `reclaimed`，与终态同事务保存。取消请求时间、完成时间和
回收事实可以分别核验。没有新增第六种 ProgramRun 状态、数据库表或迁移；不双写 JobRun。

## 装配与复现

沿用 S05 的 API、Beat、research 队列和平台 Worker。`PROGRAM_RUN_DISPATCH_ENABLED` 默认仍为 false。
启用候选运行的 Worker 需要 Docker CLI、可信 daemon、固定候选镜像，并能将其本机 `apps/api/app` 路径只读挂载。
`PROGRAM_RUN_ENVIRONMENT_ROOT` 不再决定正式 S06 任务的运行后端；不能用它启用原生执行回退。
没有自动改现有 Compose 的 socket 权限或生产 Worker 镜像；发布装配须在 S10 独立验收。

真实隔离故障矩阵：

```bash
apps/api/.venv/bin/python scripts/probe_program_run_isolation.py /tmp/wealth-os-s06-isolation.json
```

故障探针在独立临时源码目录注入内存、CPU、输出、进程和后代负载，仍使用同一 DockerSandbox 资源参数构建。
每个用例独立且不可变，避免反复覆写共享挂载文件的读取竞态。故障代码没有进入 API 或正式任务操作白名单。
脚本验证目录只读、无其它运行目录、容量拒绝、取消回收、Worker SIGKILL 后自行退出及真实 Gateway 黄金样本。

真实 HTTP/Redis/Worker/容器闭环（必须提供独立测试 Redis）：

```bash
apps/api/.venv/bin/python scripts/probe_program_run_container_worker.py \
  --broker-url redis://127.0.0.1:56386/0 --output /tmp/wealth-os-s06-worker.json
```

该探针复用既有 Worker 入口，临时建库并应用已有迁移，验证真实认证、同键重放、队列执行、重复消息和非法输入。
结束清理 API/Beat/Worker 与临时数据库。专用 Redis/PostgreSQL 由测试操作者单独清理。
代码入口：`infrastructure/program_runs/isolation.py`、`container_entry.py`、原 Worker 组合根与取消用例/API。

## 验证与限制

[S06 机器证据](wealth-os-isolation-evidence.json)记录实际镜像、源码和前置证据摘要以及探针结果。
数据库测试覆盖取消权限/幂等、请求与退出分离、失联回收、续租竞态与原子结果接收；SQLite/PostgreSQL 均验证。
量化数值仍来自公共 Gateway，故障探针不检验或重写算法。

实际结果：SQLite/PostgreSQL 专项各 35 项通过，完整 API 580 项通过、1 项既有 M6.15 失败；
Web 210 项、lint/typecheck/build 通过；Ruff 和 228 个应用文件的 mypy 通过。真实故障矩阵还覆盖
损坏结果协议与 64 个最长 Unicode 标识；最终受限容器 HTTP 闭环通过。专用测试服务与探针容器已清理。

未验证：Linux amd64、生产多机 Docker 拓扑、daemon/整机崩溃恢复、长期制品保存和完整运行控制台。
没有修改 UI，仅同步生成类型，不适用 Chrome UI 验收。没有迁移真实数据库，也没有切换 a6 依赖。
历史 M6.15 发布证据漂移仍阻断 policy/API 完整门禁；npm audit 风险登记过期且本次未取得有效计数。
这些限制阻断合并/发布全绿结论；G01 仍阻断 S10，不通过重写历史 hash 或延长登记来消除。

## S07 精确输入

下一轮为 **OS-P01-S07 结果保存与有界访问**。输入为本轮冻结容器配置、唯一 Worker/Gateway、结果 DTO、
退出/回收回执、本人查询权限和黄金风险样本。容器 tmpfs 是临时工作目录，不能被当作长期结果存储。
按 WealthQuant 公共 ArtifactStore/编解码或领域保存契约提供长期存储、稳定引用、内容校验和有界授权读取；
至少保存一个固定样本供 S08 恢复验收，同时保留纯内存返回路径。若风险结果缺少公共编码契约，应明确其阻断范围，
不得复制 writer 或将宿主展示 DTO 宣称为库技术制品。完整研究治理、模型和投资业务不作为前置。
