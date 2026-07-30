# 数据模块 G8 切换运行手册

类型：发布运行手册
状态：**工程准入已恢复，等待 DM-59 独立授权**
最后核验：2026-07-31
适用范围：`DM-50..DM-59` 离线迁移、整栈恢复与生产原子切换

本手册定义数据模块唯一允许的切换方式。`DM-61..DM-64` 已通过并恢复工程发布准入，
但 `DM-59` 仍只有在用户对具体 production 环境、维护窗口、制品版本和操作范围作出
明确授权后才能执行。本文件、代码合并、验收通过或普通部署授权都不等于生产切换授权。

## 角色与批准

执行前必须为下列角色登记姓名、时间和工单/审批引用，不允许空缺：

| 角色 | 职责 | 必须批准 |
| --- | --- | --- |
| 发布负责人 | 主持维护窗口、逐步口令和最终继续/停止决定 | 是 |
| 数据负责人 | 冻结 manifest、对账、质量与对象未引用证明 | 是 |
| 数据库负责人 | 备份、恢复点、迁移与 schema 核验 | 是 |
| 应用负责人 | API、Worker、Scheduler、Web 和消费者制品 | 是 |
| 业务验收人 | 研究、风险、绩效、交易只读冒烟 | 是 |
| 安全负责人 | 凭证、权限、对象清理清单与临时访问回收 | production 必须 |

同一人可以承担多个角色，但 production 至少需要发布负责人和另一名独立批准人。

## 时间目标

- 维护窗口：预留 120 分钟；具体起止时间由 `DM-59` 授权记录固定。
- 目标切换时间：60 分钟内完成停止写入、最终增量、迁移、部署与核心冒烟。
- 决策缓冲：20 分钟；超过 80 分钟仍未满足全部继续条件即回滚。
- 目标 RTO：从宣布回滚起 40 分钟内恢复旧制品、数据库和只读/写服务。
- 恢复点目标：旧写入停止后的最终增量导出开始前创建；允许的数据损失为零。
- 观察期：目标应用恢复写入后至少 30 分钟；观察期内不清理一次性工具或对象。

若环境实测无法达到上述时间，必须在授权前调整窗口和 RTO，并由全部批准人重签。

## 发布制品与证据

每次执行必须创建独立、不可覆盖的目录或审计位置，并登记：

- source 与 target 应用制品不可变 digest；
- 数据库备份 ref、SHA-256 和恢复验证结果；
- 旧系统冻结 export manifest、最终增量 manifest 与 disposition；
- 控制面导入、数据事实重建、质量和行数/hash 对账回执；
- Alembic revision `20260730_0112` 和旧对象零残留扫描；
- OpenAPI、Celery task、CLI、前端 bundle 与依赖图负向扫描；
- 浏览器关键工作流验收记录；
- 精确对象清理 manifest 及每个 key 的 hash、byte size、零引用证据；
- 切换 journal 和最终 receipt hash。

证据文件已存在时禁止覆盖；必须使用新的 rehearsal/cutover ID。

## 切换前门禁

以下条件必须全部满足：

1. API、SDK、Web 测试、Ruff、strict mypy、ESLint、TypeScript 与 production build 全绿。
2. 空库直接 upgrade 得到纯目标 schema。
3. 旧 head 副本 upgrade 后旧表、视图、函数、权限和外键为零。
4. 两次演练具有相同步骤序列与成功状态，故障注入可从备份恢复整套旧系统。
5. 旧 route 返回 404；OpenAPI、task registry、CLI、bundle 和运行时 import 无旧入口。
6. Source、Worker、Scheduler、对象存储、签名、Redis 和目标数据库健康。
7. production Snapshot/Release、Fitness 与核心消费者证据可用。
8. 维护窗口、RTO、恢复点、批准人、停止与回滚条件已填写。
9. 已取得 `DM-59` 对目标环境和目标制品的明确生产授权。

任一条件不满足时不得进入维护窗口。

## 原子切换步骤

每一步都必须返回非空、可 hash 的证据，并写入不可覆盖 journal。

1. **进入维护模式**：阻止新的用户写入，保留明确维护提示。
2. **停止旧写入**：停止旧 Scheduler、Worker 和 API 写路径；确认队列无运行中旧任务。
3. **创建恢复点**：生成数据库备份、旧应用制品引用和对象存储恢复证据。
4. **最终增量导出**：只读导出旧配置、审计、必要 raw/canonical/snapshot 映射和 hash；
   secret 只保留 vault 引用。
5. **导入控制面**：幂等导入 Source、Stream、DataAsset、Contract、Definition、Policy
   及审计映射；每个旧对象具有 imported/recomputed/archived/dropped disposition。
6. **重建数据事实**：写入内容寻址 RawObject，重建 ExtractionEvent、
   CanonicalPartition、Snapshot、Release 与 lineage。
7. **验证目标**：对账对象 hash、行数、schema、三时态、覆盖、manifest、质量和用途。
8. **切换应用**：部署只含目标平台的 API、Worker、Scheduler、CLI 与 Web 制品；执行
   `0112` 终局迁移。
9. **验证目标栈**：核对健康、目标 OpenAPI/task/route、SDK 查询、浏览器工作流及研究、
   风险、绩效、交易的固定 Snapshot/Release/QueryReceipt。
10. **离开维护模式**：仅在全部检查通过后恢复新系统写入并进入观察期。

## 停止条件

满足任一条件立即停止后续步骤，保留现场并评估回滚：

- 旧写入没有全部停止，或停止后仍产生新的旧事实；
- 备份 hash、可读性或隔离恢复验证不通过；
- export/import/rebuild manifest 不一致或出现未分类旧对象；
- secret 出现在 bundle、日志、OpenAPI、前端或回执中；
- Snapshot/Release、三时态、行数、schema、质量或 lineage 对账失败；
- 迁移出现意外旧对象、权限、视图、函数、外键或不可解释的数据丢失；
- 目标应用出现旧 route/task/import、fallback、dual-read 或 dual-write；
- 核心消费者无法固定 production Release，或 Fitness 重算失败；
- 维护窗口达到 80 分钟决策线仍未具备恢复写入条件。

禁止通过跳过检查、手改数据库、恢复旧兼容代码或让新系统读取旧表继续。

## 回滚条件与步骤

以下任一情况必须整体回滚：

- 目标迁移或部署无法在决策线内修复；
- 数据对账、权限、签名或对象完整性存在不确定性；
- API、Worker、Scheduler、Web 或任一核心消费者未通过；
- 新系统恢复写入后出现不可逆错误、重复事实或错误 Release；
- 发布负责人或任一必需批准人撤回继续决定。

回滚顺序：

1. 重新进入/保持维护模式并停止目标系统写入。
2. 下线目标 API、Worker、Scheduler 和 Web 制品。
3. 从已核验备份整体恢复数据库与必要对象状态。
4. 部署记录中的旧 source artifact。
5. 验证旧系统健康、队列、读写和审计；确认新系统不读取旧表。
6. 解除维护模式，记录 RTO、恢复点和失败步骤。

`0112` 不支持 downgrade；不得尝试表级逆迁移。回滚只恢复整库与旧制品。

## 观察期与临时工具清理

观察期内持续检查错误率、Run/Attempt、outbox、对象 hash、质量异常、Release head、
查询签名和四类核心消费者。观察期通过并获得发布负责人、安全负责人确认后，才可以：

- 删除一次性迁移工具和临时凭证；
- 删除临时生产副本与中间 bundle；
- 使用已验证的精确对象 manifest 清理未引用旧对象；
- 关闭旧制品快速恢复入口。

对象清理禁止 glob、prefix 或递归目录操作。任一实际对象的 hash、大小或引用数变化，
整批清理必须停止。

## 当前授权状态

截至 2026-07-30：

- `DM-50..DM-58`：代码、自动化演练和发布准入已完成。
- `DM-59`：**未授权、未执行**。
- 当前不得对真实 production 进入维护模式、迁移、部署、删除对象或回收临时工具。
