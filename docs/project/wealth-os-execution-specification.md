# 宿主执行规格

类型：当前契约与验收证据
状态：OS-P01-S04 已完成
核验日期：2026-09-21

后续状态：S05 已接通候选派发，当前行为见[Worker 契约](wealth-os-worker-execution.md)；本文保留 S04 验收边界。

## 范围与前置

本轮提供单操作 `risk.calculate` 的认证请求、固定快照、ProgramRun/attempt 持久化、幂等与查询。
复用既有 ProgramRun 领域状态机；唯一 Gateway 和平台 Worker 保持既有入口。
当前 `QUEUED` 表示请求登记，响应明确 `dispatch_status=not_dispatched`，并不表示已发消息或已计算。
不创建完整 Task 产品、技术 Run、研究项目、模型或投资业务对象。

前置为 [S01 消费盘点](wealth-quant-consumption-inventory.md)、
[S02 环境证据](wealth-quant-execution-environment.md)、[S03 调用契约](wealth-quant-gateway-contract.md)。
开工核对分支 `feat/wealth-quant-integration`、HEAD `f723bade2607c464e4944a7b5c11e0b829c1db8c`，保留既有未提交变更。
当前 wheel `wealth_quant-0.1.0a6-py3-none-any.whl` SHA-256：
`45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`。
候选 `wealth_quant-0.2.0-py3-none-any.whl` SHA-256：
`b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`。
本轮没有变更 wheel、依赖锁、Gateway 或 Worker 源码；S03 源码摘要复核通过。

## HTTP 与权限

| 接口（统一前缀 `/api/v1`） | 语义 |
| --- | --- |
| `GET /program-runs/environments` | 活跃认证用户读取服务端允许登记的候选环境 |
| `POST /program-runs` | 必须携带 `Idempotency-Key`；新建返回 202，相同请求重放返回 200 |
| `GET /program-runs/{run_id}` | 只读取当前用户的运行及冻结输入、环境；他人和不存在均返回 404 |

未认证返回 401；停用用户返回 403。owner 从认证身份注入，不接受客户端 owner、状态、队列、凭证或源码路径。
请求只接受 `operation`、`environment_profile_id`、`covariance`、`weights`、`annualization_factor`。
操作固定为 `risk.calculate`；资产数量 1—64，协方差行列与权重键完全一致，数字有限且不能是布尔值，
权重非负，年化因子为 1—366 的整数。非法请求返回 422。矩阵对称性、半正定等量化校验由 WealthQuant 负责。

先读取环境目录，取其中 `profile_id`，再提交如下正文（替换占位值）：

```json
{
  "operation": "risk.calculate",
  "environment_profile_id": "<目录中的 profile_id>",
  "covariance": {"A": {"A": 0.04, "B": 0.01}, "B": {"A": 0.01, "B": 0.09}},
  "weights": {"A": 0.6, "B": 0.4},
  "annualization_factor": 252
}
```

响应中的 `run.run_id` 是宿主运行身份；attempt 初始为 1，最大尝试次数为 1。
没有对外状态修改接口，没有 JobRun 双写，也没有量化返回值或技术 Run 引用。

## 固定输入、环境与幂等

输入经有界校验和数字规范化后存为排序规范 JSON；请求摘要覆盖操作、输入与环境 profile ID。
同用户同键同摘要返回原运行，不重新解释历史环境配置；同键改变输入或环境返回 409，需使用新键。
不同用户的相同键互不影响。当前唯一操作的 namespace 为 `risk.calculate:<owner>`，数据库以
`(owner_user_id, idempotency_key)` 唯一约束落实；新增操作时必须显式评审 namespace 与唯一约束，不能直接扩展白名单。

服务端 `app/infrastructure/program_runs/catalog.json` 固定 S03 验收的 macOS arm64 和 Linux arm64 环境。
每次新登记核对配置内容摘要和已验收调用代码摘要，漂移或不在目录中的配置返回 503。
配置携带候选 wheel/hash、Python、平台、adapter hash、源码摘要和 S03 证据摘要；不接受客户端环境正文。
配置被打包在 API 内，运行时不依赖仓库 docs 路径。三个身份须分开理解：

- `execution_environment_id`：S02 的实际 Python/依赖/平台执行身份，Worker 必须复核。
- `profile_id`：目录配置正文（不含此字段）的 SHA-256，带 `sha256:` 前缀。
- `ProgramRun.environment_hash`：已存完整环境快照的 SHA-256，绑定该次运行。

配置明确 `scope=candidate_validation_only`、`dispatch_enabled=false`。目录不是候选生产发布准入。
现有 API 仍安装 a6；S05 不得在该进程把候选身份降级为 a6 执行。

## 持久化与状态

`20260921_0128_program_runs.py` 接续 `20260820_0127`，新增独立 `program_runs` 表。
字段存储认证 owner、幂等键、请求摘要、fingerprint、状态、lock_version、输入/环境文本及领域聚合 JSON。
attempt 保留在聚合中，不引入第二个状态 owner。读取验证聚合与索引、输入/环境摘要一致。

插入通过 PostgreSQL/SQLite 原子冲突处理实现并发去重，登记与 `program_run.submitted` 审计同事务。
`save_state` 复用领域迁移规则，禁止修改固定规格，版本必须恰好加一并通过数据库条件更新，
过时更新被拒绝；`program_run.transitioned` 与更新同事务。调用方负责提交事务。
终态不可重开，不添加第六种运行状态。租约只持久化摘要；可信 Worker 的实际认领/心跳/结果接收在 S05 接通。
本轮没有对正在使用的数据库执行迁移；部署 API 前须按既有部署流程应用迁移。

实现入口：`app/domain/risk_execution.py`、`app/application/program_runs.py`、
`app/infrastructure/program_runs/`、`app/models/program_run.py`、
`app/schemas/risk_execution.py`、`app/api/v1/program_runs.py`。

## 验证与边界

新增测试位于 `tests/test_execution_specification.py` 与 `tests/test_program_run_execution.py`。
覆盖固定输入、重放、不重新解释环境、越权、停用、非法字段、环境冲突、真实并发唯一插入、
审计失败回滚、CAS、不可变规格和迁移升级/降级。既有领域测试继续覆盖取消、重试与终态规则。
SQLite 的新增测试、领域及架构组合共 44 项通过；连同 S01—S03 回归共 96 项通过；相同数据库执行测试在独立 PostgreSQL 17 中 17 项通过。
PostgreSQL 每项使用独立随机 schema 并清理；迁移只在测试数据库往返验证。
新迁移 head 断言、OpenAPI 清单与生成 TypeScript 已同步，相关 5 项测试通过；既有路径和 schema 无改变。
Ruff、221 个应用文件的 mypy、事实所有权、消费盘点、实现清单和状态语义检查通过。
Web lint、类型检查、210 项测试与构建通过，仅同步生成类型，未改 UI。
完整 API 复跑结果为 562 项通过、1 项失败；唯一失败为既有 M6.15 历史证据审计。
完整 policy/API 门禁仍受既有 M6.15 相邻工程历史发布证据漂移阻断；Web 门禁的 npm audit 风险登记
于 2026-09-15 到期，本次审计结果未返回有效计数，因此未取得完整门禁通过结论。
这些发布门禁须在合并/发布前由对应 owner 复核，不能延长登记日期或改写历史 hash 来掩盖。

```bash
cd apps/api
.venv/bin/python -m pytest tests/test_execution_specification.py tests/test_program_run_execution.py tests/test_program_run_domain_contract.py tests/test_python_package_architecture.py -o addopts='' -q
# 使用专用测试数据库时，设置 WEALTH_OS_EXECUTION_TEST_DATABASE_URL 后运行 test_program_run_execution.py。
```

未验证：生产迁移、HTTP→队列→真实 Worker、消息重复投递、运行恢复、结果存储、Linux amd64 和 UI。
本轮未修改页面，不适用 Chrome UI 验收。旧 M6.15 相邻工程发布证据漂移仍是既有边界，不重写历史证据。
G01 正式发布准入继续阻断 S10，不阻断 S05 候选隔离执行。

## S05 精确输入

下一轮为 **OS-P01-S05 队列与 Worker 调用**：

1. 以本轮 `run_id`、冻结输入/环境、初始 attempt 和 `lock_version` 为输入；复用现有平台 Celery Worker 与 research 队列。
2. 将登记与派发可靠性连接起来，定义事务发件箱或等价可恢复派发，不能只在事务外 fire-and-forget；修改当前固定 `not_dispatched` 响应为可核验派发事实。
3. Worker 必须复核冻结的执行环境 ID、wheel/hash、adapter hash；调用唯一 Gateway 的 `calculate_risk`，禁止回退 a6 或复制风险算法。
4. 在现有领域认领/租约/心跳和仓储 CAS 上接通可信执行入口，验证重复消息、过期版本、Worker 丢失及错误接收；不并行写旧 JobRun 作为同一运行的事实源。
5. 接收最小风险结果与审计；公共结果编码/保存遵循库契约，完整制品持久化和恢复按后续轮次推进。
6. 保持候选隔离和生产依赖不变。平台调度属于 OS；新增量化读写/算法缺口登记到 WealthQuant 公共契约并注明具体阻断轮次。
