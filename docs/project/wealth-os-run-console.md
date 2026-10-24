# 基本运行控制台

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：当前实现与验收契约
轮次：OS-P01-S09
核验日期：2026-10-24
范围：固定 `risk.calculate` 的本人运行入口；默认依赖切换属于 S10

## 开工证据与制品

承接 `feat/wealth-quant-integration`、HEAD `f723bade2607c464e4944a7b5c11e0b829c1db8c` 及 S01—S08 未提交变更。
开工逐项核对 S08 机器证据中的 44 个源码/契约 hash、5 个 fixture hash、4 份前置证据及两个 wheel，全部一致；
前置执行测试 81 项通过。旧证据保留原字节，本轮覆盖的源码列在[机器证据](wealth-os-run-console-evidence.json)的 `superseded_s08_sources`。

| 输入 | 本轮实际身份 |
| --- | --- |
| API 已安装/默认 vendor | `wealth-quant==0.1.0a6`；wheel SHA-256 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 隔离候选 wheel | `../wealth-quant/dist/wealth_quant-0.2.0-py3-none-any.whl`；SHA-256 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |
| profile | `sha256:8695e7c904858a4d953c0f2de1b72f49540a8bc6c33644ad31a7a4c0b82dcede` |
| environment | `sha256:f0c9367137c7640db15d7729a51d093987e3b263384dd5bfb79a13307acf381f` |
| 实测镜像 | `sha256:081cdd7966cfb22cb1bfc9820617f8180ef734783f5d651a6e75beb64de6385e`；Linux arm64、Python 3.12.11 |

唯一 `WealthQuantGateway`、环境目录、隔离入口和候选依赖未改动；前端经平台 API 调用原命令，Worker 仍是既有 Celery 组合根。
运行控制台不导入量化库、不计算风险、不承接技术 writer，不增加可选量化后端。

## 用户入口与调用

原 canonical `/tasks/runs` 在既有 MainShell 内替换运行工作区；其余 Task、通知、搜索仍保留当前框架。
主流程为“发起风险计算→观察运行→查看结果”，输入为有界的权重、协方差、年化系数和固定环境，可选择长期保存。
表单只检查 JSON 对象、大小和基础输入格式，量化约束仍由 API 与 WealthQuant 公共契约判断。

| API | 控制台用途与边界 |
| --- | --- |
| `GET /api/v1/program-runs/environments` | 只返回允许的版本/平台/hash、环境身份与服务端执行/存储可用配置；不返回宿主路径或源码清单 |
| `GET /api/v1/program-runs` | 本人五态筛选；默认 20、最大 50 条，按创建时间与 UUID 倒序 keyset 分页 |
| `GET /api/v1/program-runs/{run_id}/console` | 本人安全详情；输入、环境、attempt、结果引用与展示投影 |
| `GET /api/v1/program-runs/{run_id}/events` | 本人脱敏宿主事件；默认 30、最大 50 条，独立 keyset 分页 |
| `POST /api/v1/program-runs` | 复用 S04 冻结快照和 `Idempotency-Key`；网络失败后相同输入复用键 |
| `POST .../{run_id}/cancel` | 复用取消命令；预期版本与稳定请求键，确认退出前显示“取消待确认” |
| `POST .../{run_id}/retry` | 复用 S08 本人终态新建重试；新 run_id，保留原输入/环境和来源，不重新打开原终态 |
| `GET .../{run_id}/result`、`POST .../{run_id}/restore-result` | 按 S07/S08 原引用公共 reader 验真；读取或修复展示，不重算、不改终态 |

`runId` 深链和 `#run-detail` 定位详情，刷新保留选择；`status` 筛选，已有 `runStatus` 输入可读，重新筛选统一成 `status`。
`before` 只接受服务端游标；非法筛选给出说明，非法游标返回可重试错误。其他领域 `object` 明确提示尚未接入，不能将风险列表冒充回测/研究结果。
列表每 5 秒刷新；活动详情/最新事件每 3 秒刷新，历史事件页和终态详情停止定时刷新，后台标签页不持续轮询。
缓存按本人身份隔离，失去订阅即回收；请求接受 AbortSignal，切换本人或运行时不保留上一份私有详情。

## 状态、耗时与日志

领域仍是 `QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED` 五态，页面 `phase` 只是服务器只读派生值。

| 展示阶段 | 事实来源 |
| --- | --- |
| 排队中 | 首次 attempt 尚未认领 |
| 等待重试 | 已追加的 attempt 尚未开始，展示 `retry_not_before`；不表示算法正在续算 |
| 执行中 | 当前 attempt 已开始，且无取消请求 |
| 取消待确认 | 已登记取消请求，运行尚未终结；不会提前显示已取消 |
| 已成功/已失败/已取消 | 已记录的运行终态 |

排队累计为每次 attempt 的排队时间之和（直到开始、未开始即结束，或本次服务器采样时刻）；
执行耗时为已开始 attempt 的开始到结束/采样的墙钟时间之和，包含中断等待，不是 CPU 用时。
不显示虚构百分比或算法步骤。重试失败分类来自宿主已登记错误码，不以 HTTP 成功冒充计算成功。

事件从现有 AuditLog 投影，并先确认 run 属于本人；仅允许显式的 ProgramRun action，
消息使用固定中文模板，忽略原始 `message` 及除有效 attempt 编号外的 `details`。
不输出 lease/token、路径、进程 stdout/stderr 或凭证；旧事件缺少编号时明确说明。
`process_reaped` 只表示“已记录宿主处置”，不从事件名称推断进程实际退出；取消终态仍由原恢复/回收逻辑确认。

结果展示五个风险数值及方差贡献表。展示投影与“原始结果已验真”明确区分：
后者只在公共 reader 成功后出现；读取失败保留明确标注的投影，不冒充原始结果或静默重算。
成功但投影缺失时可用原引用修复；无长期引用则说明无法从存储恢复。

## 持久化与权限

迁移 `20261024_0132` 在同一 `program_runs` 表增加 UTC `created_at` 列及
`(owner_user_id, created_at, id)` 索引。分批从既有聚合快照回填，保留快照原字节；仓储读取交叉核对创建时间。
迁移只在临时 SQLite/PostgreSQL 与专用浏览器数据库验证，未应用到现有 development 或 production 数据库。

列表强制当前用户条件；详情、事件、读结果和操作均执行原 owner 权限。其他用户与不存在的 run 返回相同 404；
未认证会话由现有认证流程处理，禁用用户不能获得控制台数据。前端按钮只是服务端允许动作的投影，不能替代权限、CAS 或幂等校验。

## 实际验收

机器结果与源码/截图 hash 见[证据](wealth-os-run-console-evidence.json)，测试用例入口：

- `apps/api/tests/test_program_run_console.py`：本人 keyset/并发新记录、筛选/游标限制、脱敏及越权、纯进程内投影、已有行迁移不变。
- `apps/web/src/features/program-runs/runs-workspace.test.tsx`：空态/禁用、非法输入/失败保留幂等键、真实 DTO 详情、取消待确认、重试来源、结果验真失败、越权无旧详情和投影修复。

前端完整 218 项通过；最终文案调整后定向 11 项（8 项控制台、3 项公共 client）通过。
API 完整 623 项中 622 项通过、1 项既有 M6.15 断言失败，零 skip；运行控制台/执行/恢复/隔离/结果/Worker 的 PostgreSQL 定向 74 项通过。
Ruff、mypy（234 文件）、Web lint/typecheck/build、OpenAPI/生成类型、单一权威/架构及相关文档契约通过。
`policy` 被现有 M6.15 相邻发布证据漂移阻断，audit 被过期登记及不可用计数阻断，不作为本轮新增功能失败消除或跳过。

通过 Use Computer 操作真实 Google Chrome，连接本轮独立 Web/API、PostgreSQL、Redis、Celery Worker/Beat 和固定 Docker 镜像。
浏览器使用合成账户和两个资产输入，不使用界面 mock。已完成的实际步骤：

| Chrome 操作 | 实际结果 |
| --- | --- |
| 登录、空列表、发起表单、非法 JSON、键盘 Tab/提交 | 空态可恢复，非法输入留在表单，字段关联及禁用态有效 |
| 提交并长期保存→队列→成功→读取原始结果 | `a679adbc-f581-4601-b3d4-9120368cf005` 成功，日方差 `0.00033600000000000004`，公共 reader 验真成功 |
| 刷新深链、移除该样本展示投影→刷新→原引用修复 | run 保持成功，投影版本为 2，内容标识不变 |
| 有控制的过期租约窗口→等待重试→Worker 执行 | `92199821-e6fd-4e5e-945e-1d45db62e61b` 第 2 次 attempt 成功，页面明确“重新执行” |
| 执行中的受控窗口→请求取消→取消待确认→维护回收 | `0695ff06-3690-4b8c-a99d-3571c85202a4` 最终取消，未提前宣称退出 |
| 从已取消运行按原输入新建重试 | `c26ffb00-0646-4824-8d7e-8920b8310c81` 新身份成功；父运行仍取消，fingerprint 相同 |
| 负协方差输入 | `5406c484-f2e2-4234-a17e-dc5bf52e7740` 由库返回 `input_invalid`，不提供自动重试 |
| 390×844 窄屏、桌面与 Chrome 控制台检查 | 窄屏状态换行问题已修复；详情保留输入/环境/事件/结果，无 Chrome 运行错误；[窄屏截图](evidence/os-p01-s09/console-mobile.png) |

取消与重跑通过原提交/认领/回收用例种入失联窗口，并暂停/恢复本轮 Worker 后由真实维护、队列与受限容器完成。
这证明这些确定性故障窗口的页面及运行语义，未模拟整机断电、真实超长量化算法或生产事故。
分页额外样本使用原提交/取消命令在同一事务种入，不向界面注入假列表。

补验边界：分页已在 HTTP 验证 20＋6 条无重复，其他用户的详情/事件均为 404，相关权限与错误展示有自动测试。
后续 Chrome 的分页筛选、其他用户深链与精确 1440×900 桌面补验被 macOS 锁屏阻断，已请求人工解锁，
未用其他浏览器或自动化接口冒充图形验证。已完成的原生桌面窗口与 390×844 主流程验收如上；这三项补验未标记通过。

## 外部缺口与下一轮

| 缺口 | owner | 阻断轮次 | 精确解除条件 |
| --- | --- | --- | --- |
| G01 正式候选准入与旧 CI 身份迁移 | WealthQuant 发布；WealthOS 消费/CI | OS-P01-S10 | 同一 wheel、发布证明、公共错误/黄金契约与环境镜像身份可核对；按 S01 迁移旧 M6.15 断言，保留旧证据字节，禁止直接刷新历史 hash |
| OS-AUDIT-REGISTRATION | WealthOS 依赖维护 | OS-P01-S10 | 取得有效 npm audit 计数并复审 2026-09-15 到期登记；不以延长日期、空计数或跳过审计替代 |

本轮没有新增 WealthQuant 算法或读写能力缺口。候选仍只接风险操作，其余 26 个候选公共方法失败关闭，
不扩大到因子/回测页面、完整研究治理、模型或投资业务。
本轮专用 API/Web、Worker/Beat、PostgreSQL/Redis 已停止并清理；表内 UUID 只标识此次一次性验收，不能在默认部署直接查询。
既有 development 的依赖与数据库尚未切换，控制台正式可用需在 S10 完成迁移和启用；不能把隔离环境的主流程验收解释为默认部署已经就绪。
下一可开始轮次为 **OS-P01-S10 切换与运行时验收**，精确输入与完成条件以[唯一计划开工卡](wealth-os-development-plan.md#14-下一轮开工卡与复用提示词)为准。
正式发布需先解除上述阻断；本轮未切换 vendor/lock/镜像目录、未启用默认部署。

未验证边界：Linux amd64、跨主机共享存储/多 Docker daemon、整机断电或 daemon 崩溃、长期备份恢复、
生产级吞吐/容量、上述 Chrome 补验及现有业务库发布迁移。S07 原始持久样本与 S08 证据保持原字节，不能用本轮新 manifest 覆写历史身份。
