# 队列与 Worker 调用

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：当前契约与验收证据
状态：OS-P01-S05 已实现，正式发布准入仍关闭
核验日期：2026-09-21

后续状态：S06 已将正式任务接入受限容器并增加取消接口，见[隔离契约](wealth-os-process-isolation.md)；本文保留 S05 时点验收。

## 前置与边界

本轮承接 [S04 宿主请求](wealth-os-execution-specification.md)、[S03 唯一 Gateway](wealth-quant-gateway-contract.md)
及 [S02 固定环境](wealth-quant-execution-environment.md)。开工分支仍为 `feat/wealth-quant-integration`，
HEAD 为 `f723bade2607c464e4944a7b5c11e0b829c1db8c`；原有未提交变更保留。
现行 a6 wheel SHA-256 为 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`，
候选 0.2.0 为 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`，已重新读取实际文件核对。
S04/S02/S03 的开工回归 50 项通过。没有修改这两个 wheel、依赖锁或唯一 Gateway 源码。

HTTP 不等待计算。既有平台 `celery_app` 增加两个命名任务，现有 `CeleryJobDispatcher` 增加风险派发方法。
候选环境的包集合不包含 Celery/SQLAlchemy，因此平台 Worker 管理固定解释器子进程，子进程在本机导入唯一
`WealthQuantGateway.calculate_risk`。这不是 WealthQuant HTTP 服务，不新增调度器，也不复制算法或技术 writer。
旧四类 JobRun 调用继续原路运行；本轮 ProgramRun 不双写旧 JobRun。

## 请求到结果

1. 新请求在同一事务保存 ProgramRun、输入/环境、审计及 `delivery_due_at`，该字段组成同表事务发件箱。
2. Beat 每 10 秒向 research 队列投递 `wealth_os.program_run.maintain`；维护任务扫描最多 100 个到期请求，
   经唯一 dispatcher 发送 `wealth_os.program_run.execute`，消息只含 `run_id`。
3. broker 确认后记 `published_at`、投递次数和审计。发送失败保留待发；发送后未记账的崩溃允许重投。
   已发送但 30 秒未被认领的 QUEUED 请求再次投递，避免消息丢失或尚未启用的 Worker 吞掉请求。
4. Worker 用领域 `claim_current_attempt` 和数据库 CAS 原子认领，原始 lease token 仅在进程内，数据库只存 hash。
   RUNNING/终态收到重复消息直接返回，不执行算法或重复写结果。
5. 子进程启动前核对冻结 adapter/code hash 和实际 wheel/hash，Gateway 再核对固定执行环境 ID、Python、
   平台、隔离解释器、完整包集合、安装内容与目录就绪。错误身份不回退到 a6。
6. 计算每等待 5 秒续租，lease 有效 30 秒，子进程墙钟上限 60 秒；超时或续租失败均 kill/wait 回收直接子进程。
7. 接收时再验证 token、RUNNING 状态和租约时效。成功状态、Gateway DTO 有界投影及接收审计同事务提交。
   结果字段、资产集合与有限数值被验证；投影供本人详情查询，不冒充完整技术制品。
8. 维护任务利用 `lease_expires_at` 索引找过期 RUNNING，将其标为 FAILED，错误码 `worker_lease_expired`。
   当前最大 attempt 为 1，不自动重复计算；恢复或增加重试预算由后续明确政策决定。

`dispatch_status` 为 `not_dispatched/pending/published`，只描述派发事实，不扩张 ProgramRun 五态。
`published` 表示 broker 曾确认，不等于已执行。原 S04 冻结 `dispatch_enabled=false` 的历史运行不自动派发；
相同键重放仍读取原快照。新候选配置改为 `dispatch_enabled=true`，产生新 profile ID，既有请求不改写。
登记环境身份与宿主启用开关分别管理：目录可登记不等于机器已启用派发，更不等于生产发布准入。

输入错误归为 INPUT；环境不符归为 INFRASTRUCTURE；墙钟超时归为 TIMEOUT；运行/协议失败归为 PROGRAM。
审计不记录输入、token、原始异常或凭证；接收审计记录 attempt、Worker、排队/执行耗时。
真实子进程还返回 OS 计量的 CPU 秒、峰值 RSS 字节与墙钟耗时，作为审计计量，不属于量化结果字段。

## 装配与迁移

新增迁移 `20260921_0129` 接续 `0128`，增加发件箱、租约索引和结果投影字段。实际开发/生产库未应用迁移。
API、Worker、Beat 必须连接同一 OS 数据库与 broker，按既有流程先升级数据库。
在隔离候选宿主配置：

```bash
PROGRAM_RUN_DISPATCH_ENABLED=true
PROGRAM_RUN_ENVIRONMENT_ROOT=/absolute/path/to/prepared-s02-environment
```

复用既有 `CELERY_RESEARCH_QUEUE`。未设启用开关时，API 可以登记 pending 请求，维护和执行任务不运行。
只有启用候选的 Worker 应消费该队列；多平台配置必须与冻结 profile 匹配，当前不自动跨平台路由。
候选根目录由管理员装配，客户端不能提交路径。子进程使用 `-I -B`，不继承 DB、broker 或用户凭证环境变量。
开启前需确认 API 代码及候选目录和记录的摘要一致。关闭开关会暂停派发，不取消已在执行的子进程。

复现真实闭环（broker 必须为独立测试 Redis）：

```bash
apps/api/.venv/bin/python scripts/probe_program_run_worker.py \
  --environment-root /absolute/path/to/prepared-s02-environment \
  --broker-url redis://127.0.0.1:56385/0 \
  --output /tmp/wealth-os-s05-worker-evidence.json
```

脚本自动创建临时 SQLite、应用迁移、启动真实 HTTP/Beat/Celery 进程，注册用户并提交/查询黄金风险样本，
验证同键重放、真实重复消息和非法输入，结束清理进程与数据库。不安装或切换量化依赖。
代码入口为 `application/program_run_worker.py`、`infrastructure/program_runs/{worker,process,child}.py`、
`workers/program_run_tasks.py`；请求、仓储、dispatcher 和 Celery 装配沿用原入口。

## 验证与未验证边界

机器证据见 [S05 Worker 证据](wealth-os-worker-evidence.json)。专项覆盖 broker 失败、发送确认丢失、
并发重复认领、权限、幂等、CAS、错误分类、过期租约、迟到结果、事务回滚、子进程清理及新旧迁移往返。
真实 macOS arm64 上的 HTTP/Redis/Worker/候选 Gateway 黄金样本通过，重复消息仅产生一次接收审计，非法输入返回 input_invalid。
64 个最大长度中文资产标识的真实子进程调用通过，输入协议未截断。
专项组合 69 项、独立 PostgreSQL 29 项通过；完整 API 574 项通过、1 项既有 M6.15 审计失败。
Ruff、226 个应用文件的 mypy、消费盘点、事实所有权、实现清单和状态语义守卫通过。
Web lint、类型检查、210 项测试与构建通过；完整 Web 门禁仍被下述 npm audit 阻断。
本轮专用 Redis/PostgreSQL 容器和测试 HTTP/Worker/Beat 进程已清理。
仅同步前端生成类型，未修改 UI，不适用 Chrome 图形化验收。

未验证 Linux arm64/amd64 的完整 Worker 链、生产迁移、生产多 Worker 拓扑、崩溃后进程树回收、
CPU/内存强制配额、目录写隔离和用户取消入口。当前只有直接子进程墙钟与回收边界，不能称为完整沙箱。
完整制品保存/校验/恢复分别由 S07/S08 承接；数据库 DTO 投影不替代库公共持久化契约。
既有 M6.15 两仓发布证据漂移阻断 policy/API 完整门禁，npm audit 登记于 2026-09-15 过期且本次未返回有效计数；
没有改写历史证据或延长风险登记。G01 仍阻断 S10 正式依赖切换，不阻断下一轮隔离验证。
本轮没有新增量化算法/读写缺口；量化后续缺口仍交 WealthQuant 公共契约。

## S06 精确输入

下一轮 **OS-P01-S06 进程隔离与资源控制**：以本轮唯一 Worker、CandidateProcess、冻结快照、lease/CAS、
结果接收和机器证据为输入，增加每运行受控目录、并发上限、CPU/内存/输出强制边界、进程树终止与回收。
取消请求与实际进程退出须分别记录，失效租约不得接收迟到结果。使用同一风险样本验证超时/超限、
跨运行目录写入拒绝、Worker 硬退出和资源清理；不新建第二套执行事实或提前引入完整研究治理。
