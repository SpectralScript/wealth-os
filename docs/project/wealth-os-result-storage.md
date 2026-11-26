# WealthOS 结果保存与有界访问

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


本文是 OS-P01-S07 的宿主契约，承接[进程隔离](wealth-os-process-isolation.md)和
[Worker 调用](wealth-os-worker-execution.md)。实际 wheel、环境、源码、固定样本与验证证据记录于
[S07 机器证据](wealth-os-result-storage-evidence.json)。S03、S06 的历史证据保留原有摘要，
新实现使用新环境配置身份，不覆写旧请求的冻结快照。

后续状态：S08 已实现[重试与恢复](wealth-os-run-recovery.md)，包括本页固定字节的原引用关联。
本页与机器证据保留 S07 时点的范围和摘要，不代替 S08 当前行为。

## 分工与调用顺序

提交风险请求可选 `persist_result`，默认 `false`。该选项进入请求幂等身份与配置摘要；同一幂等键
更改保存选项返回冲突。纯内存路径继续返回已有风险 DTO 展示投影，不要求 Workspace 或技术研究 Run。

设置 `persist_result=true` 后，既有平台 Worker 依次完成：

1. 在冻结环境的计算容器中，通过唯一 `WealthQuantGateway.calculate_risk` 获得有界 DTO。
2. 确认计算容器退出且回收，再启动独立 I/O 容器。它沿用同一平台执行器、固定镜像、代码身份、
   资源政策和并发槽位，只获得本次运行的长期 `store` 叶目录。
3. 唯一 Gateway 的 `save_risk_result` 调用候选库公共
   `LocalArtifactStore.put_json(ArtifactKind.RISK_REPORT, ...)`；随后用公共 reader 回读并核对正文。
4. 宿主保存接收凭据；在租约仍有效且没有待处理取消的情况下，将成功状态、展示投影、公共引用与
   接收审计放入同一数据库事务。

WealthQuant 负责 canonical JSON 编码、内容 hash、manifest、不可变发布和回读完整性校验。
WealthOS 负责配置存储、权限、运行关联、容量、保留政策及展示。这里保存的正文是
`wealth-os.risk-dto/v1` 宿主 DTO；`RISK_REPORT` 是公共用途标签，本轮没有宣称实现库领域
`RiskReport` 的完整编码、注册或恢复契约。

计算容器仍仅使用独立 tmpfs；长期根目录不进入计算容器。I/O 容器没有其它运行目录、数据库凭证、
broker 凭证或宿主控制接口。读取时当前运行的 `store` 以只读方式挂载，候选环境就绪探针使用独立
可写 tmpfs。没有第二个 Gateway、量化后端或独立业务 Worker。

## 配置与持久化

`PROGRAM_RUN_RESULT_ROOT` 默认为未配置，对应 `Settings.program_run_result_root=None`。
申请长期保存但未配置根目录时，提交入口返回 503。部署者须提供受管的绝对本地目录，其自身与祖先
不得是符号链接；API 与 Worker 必须访问同一结果存储，并能将当前运行叶目录提供给受控容器。
多机共享路径与 Docker daemon 挂载拓扑需要另行验收。

迁移 `20261024_0130_program_run_results.py` 以前一迁移 `20260921_0129` 为基础，在现有
`program_runs` 表增加 `persist_result` 和 `result_reference`。旧记录默认不保存长期结果；本轮
不增加制品 registry，不双写 JobRun，不改写既有运行快照。

```text
PROGRAM_RUN_RESULT_ROOT/
  .admission.lock
  <ProgramRun UUID>/
    receipt.json
    store/
      <WealthQuant 公共 writer 维护的对象与 manifest>
```

宿主数据库保存完整公共 `ArtifactRef` 字段用于所属 store 回读；HTTP 只暴露内容 hash、manifest hash、
用途、媒体类型和字节数摘要。客户端不提交 locator、存储路径或任意制品引用。

## 容量与文件边界

每次保存前和读取前，宿主验证当前运行目录及 store；不依赖库构造参数证明读取有界。
候选 `LocalArtifactStore.maximum_object_bytes` 在写入时生效，公共 reader 自身会读取对象与
manifest，因而宿主必须先完成容量和文件类型预检。

| 对象 | 本轮限制 |
| --- | --- |
| 单个风险正文或 store 内普通文件 | 不超过 32768 字节 |
| store 内所有普通文件合计 | 不超过 4 × 32768 字节 |
| store 目录树 | 最多 32 个条目，包含遍历的目录本身；边遍历边计数 |
| 文件类型 | 只允许普通目录和普通文件；拒绝符号链接、FIFO 和其它特殊文件 |
| 接收凭据 | 普通文件，不超过 8192 字节 |
| 根目录入场 | 除容量锁外，最多保留 256 个运行条目 |
| 容量锁 | 普通文件，独占锁覆盖计数与运行目录创建；等待有界 |

受管根目录和每运行上级仅供宿主用户访问。只有当前运行的 store 叶目录提供给容器 UID 写入，
其它运行叶目录从不挂载。宿主通过 `lstat`、大小和目录树预检拒绝非普通对象；公共 reader 随后校验
引用与 manifest 的身份、canonical 编码、对象实际大小和内容 hash。权限检查、容量检查和库完整性
检查缺一不可。

保留政策为保留至管理员归档。本轮没有自动到期删除；容量满时拒绝新的长期保存，不静默覆盖已有
结果。管理员归档必须协调数据库引用和实际目录；移除后对应读取作为失效引用处理。自动归档、
备份、恢复以及跨主机容量控制不在本轮验收范围。

## 有界读取 API

`GET /api/v1/program-runs/{run_id}/result?max_bytes=32768` 先复用既有认证和本人查询权限，
只有成功且已登记长期引用的运行才进入存储读取。`max_bytes` 必须为 1—32768 的整数，并在启动
I/O 容器前与已登记的 `byte_count` 比较。

成功响应包含 `contract: "wealth-os.risk-dto/v1"`、公共引用摘要 `reference` 和风险 DTO `result`。
宿主接收凭据必须与数据库的 `run_id`、`request_hash` 及完整引用一致；客户端不能用其它引用替换它。
公共 Gateway 只读取 `risk_report`、`application/json`、不超过 32768 字节的 JSON object，平台还核对
风险 DTO 字段、资产集合与有限数值。

| 场景 | HTTP 行为 |
| --- | --- |
| 他人运行、不存在或没有已登记长期结果 | 404 |
| 停用用户 | 403 |
| 无效的 `max_bytes` 参数 | 422 |
| 结果超过请求预算或受管文件容量 | 413 |
| 接收凭据、对象或 manifest 缺失、损坏、不匹配 | 410 |
| 容器控制或退出确认不可用 | 503 |

普通运行详情继续提供展示投影及引用摘要。有界读取入口通过公共 reader 重新验真，不以数据库投影
代替制品回读，不向客户端返回宿主路径或底层异常详情。

## 失败、取消与恢复凭据

库 writer 和文件系统无法加入数据库事务。因此顺序是先写入并回读制品，再保存宿主接收凭据，最后
以有效租约和聚合 CAS 接收成功。接收成功的终态、展示投影、完整引用及审计同事务提交；保存失败
不得把申请长期保存的运行标为成功。

I/O 期间继续使用既有心跳和取消检查。取消请求优先于成功接收；需要确认当前 I/O 容器退出并回收，
才接收取消终态。保存失败分支保留已确认的退出事实。租约失效或无法确认容器回收时，不提交成功或
伪造取消完成，交由既有失联回收路径处置。

进程可能在写入成功后、数据库提交前退出。`receipt.json` 固定
`run_id`、`request_hash` 和完整公共引用，并进行落盘同步；它是 S08 关联孤儿制品的宿主证据。
凭据存在不代表运行已成功，也不绕过租约、权限、CAS 或库回读校验。只有正文、manifest 或半成品，
没有有效接收凭据时，不得自动归属给某个业务运行。

## 验证入口与边界

本轮机器证据为 [wealth-os-result-storage-evidence.json](wealth-os-result-storage-evidence.json)。
固定样本入口为
`apps/api/tests/fixtures/wealth_os/risk_result_store/golden-entry.json`，用来关联固定输入、环境、
宿主接收凭据与公共制品引用；样本中的技术文件仍由候选库公共 writer 生成。

验证应覆盖可选纯内存路径、保存后公共回读、同键重放、本人授权、预算拒绝、缺失和篡改、特殊文件、
并发容量入场、写入期间取消、持久化接收事务以及实际受限容器闭环。执行结果与数字以本轮机器证据
为准，不能沿用 S06 的测试数量宣称 S07 验收。

2026-10-24 验证：结果/迁移专项 25 项、PostgreSQL 完整执行专项 43 项、Gateway/准入专项 30 项通过；
完整 API 590 项通过，唯一失败为既有 M6.15 相邻工程发布证据漂移。Web 210 项、lint/typecheck/build
通过，npm audit 仍因 2026-09-15 风险登记到期及计数不可用而未通过。Ruff、229 个应用文件的 mypy、
消费盘点和所有权/实现/状态守卫通过。真实 HTTP/Worker 持久化、只读新容器重开、篡改/缺失拒绝通过；
固定字节保留供 S08，临时进程和专用测试容器已清理。

旧 CI 断言迁移登记：`test_pinned_release_still_declares_existing_adapter_imports` 继续检查全部旧 a6
adapter 导入，对 S07 两个显式候选专用方法单独检查 a6 守卫先于公共导入执行。静态扫描器仍扫描完整
源码并如实报告 a6 不支持的新模块；没有放松扫描器、发布门禁或旧方法的断言。S03 源码等价守卫仅将
两个已扩展的 Gateway 文件接到 S07 补充摘要，原始 S03 数值/错误/生命周期证据继续保留并校验。

未验证边界包括生产多机存储与 daemon 拓扑、Linux amd64、长期备份与灾后恢复、读取侧 QPS 和
容量规划。UI 未改，本轮不包含 Chrome 页面交互验收。默认依赖切换和生产装配继续按既有发布轮次
处理；历史 M6.15 及其它门禁问题仍需按各自证据判断，不覆写历史 hash 以消除失败。

## S08 精确输入

下一轮为 **OS-P01-S08 重试与中断恢复**。输入是 S07 固定样本入口、机器证据、冻结执行环境、数据库引用、
宿主 `receipt.json`、受管 store、既有权限和 ProgramRun 状态/CAS 契约。

S08 必须证明重启后的成功运行可继续关联并回读原引用；对“制品与凭据已落盘、数据库接收尚未完成”
的窗口，核对运行身份、请求摘要、完整引用及库 reader 的完整性结果后，明确孤儿的关联或隔离处置。
过期租约、取消请求、失效引用、缺失凭据和不匹配正文均需有明确结果。凭据不能直接授权重写终态，
恢复也不能以重新计算或复制 writer 替代旧字节验真。纯内存样本没有可恢复制品，不能冒充恢复成功；
需要重跑时按该轮验收的固定输入、新 attempt 与重试政策处理。只有库明确提供 checkpoint 能力时才
讨论算法续算。完整研究治理、模型、投资业务及完整领域 RiskReport 编解码不作为这条恢复闭环的前置。
