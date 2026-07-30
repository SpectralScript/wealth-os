# 数据模块 G8 发布准入记录

类型：阶段验收
状态：**发布准入已撤销；仅保留离线迁移与清除证据**
核验日期：2026-07-30
范围：`DM-50..DM-58`

## 结论

> 2026-07-30 最终验收复核发现正式 Worker、outbox、production 数据访问/存储和
> 可观测性没有闭合，本记录原“可发布”结论失效。详见
> [数据模块最终验收报告](data-module-final-acceptance.md)和开发计划 `G9`。
>
> 2026-07-31 后续 `DM-61..DM-64` 已完成并恢复工程发布准入。本文件保留为 G8
> 历史证据，当前结论以最终验收报告为准；`DM-59` 仍未授权、未执行。

G8 的离线迁移、旧代码强制清除、终局 schema 清理和两次离线切换演练证据仍然有效。
仓库运行时没有兼容 facade、fallback、dual-read 或 dual-write；旧 API、Worker
task、CLI、前端路由和旧表不再属于目标制品。

本记录本身不表示“可发布”。`DM-61..DM-64` 的重新准入证据记录在最终验收报告；
`DM-59` 真实 production 原子切换没有获得授权，也没有执行。

## 子任务证据

| 子任务 | 结果 | 主要证据 |
| --- | --- | --- |
| `DM-50` | 通过 | 只读确定性 LegacyBundleExporter；重复导出 hash 一致；secret 仅保留 vault 引用 |
| `DM-51` | 通过 | 控制面幂等导入；每个旧对象固定 disposition；篡改和未分类对象失败关闭 |
| `DM-52` | 通过 | RawObject 内容寻址、ExtractionEvent、canonical、Snapshot/Release 和 lineage 重建；行数/schema/三时态/manifest 对账 |
| `DM-53` | 通过 | 显式十步切换状态机、不可覆盖 journal、备份证据与故障整栈恢复 |
| `DM-54` | **复核不通过** | 虽已删除旧入口，但 Data Worker 只有维护任务，没有执行 TaskRun 的 dispatcher/handler |
| `DM-55` | 通过 | 主导航只保留七个目标工作区；旧 items/products/market-data/legacy 页面和 client/type/test 删除 |
| `DM-56` | 通过 | 旧 route、application、DataHub、provider/adapter/job、ORM、task、CLI、配置与文档入口删除；denylist 归零 |
| `DM-57` | 通过 | Alembic `0112` 终局清理；空库与旧 head 路径均得到纯目标 schema；精确对象清理 manifest 禁止 glob |
| `DM-58` | **发布结论撤销** | 两次离线演练证据保留；未覆盖正式 Run 执行链、production 存储/查询和监控 |

## 两次演练

自动化使用两个独立 production-equivalent 副本身份：

- `production-copy-rehearsal-001`
- `production-copy-rehearsal-002`

两次均按以下固定步骤执行：

```text
enter_maintenance
stop_legacy_writers
create_restore_point
final_incremental_export
import_control_plane
rebuild_data_facts
validate_target
switch_application
verify_target
leave_maintenance
```

两次步骤和状态一致，journal 不能覆盖。另在 `verify_target` 注入失败，验证恢复回执
闭合到旧应用制品和数据库备份，且 `legacy_reads_required=false`。

第二次演练的对象清理清单固化在
`apps/api/tests/fixtures/data_cutover/production-copy-rehearsal-002-object-cleanup.json`。
清单包含精确 key、SHA-256、byte size、`reference_count=0` 和核验证据；读取时重算
manifest hash。实际 production 必须在 `DM-59` 重新生成环境专属清单，禁止复用演练
对象。

## 数据库与对象终局

- 空数据库直接升级到 `0112` 后只存在目标 schema。
- 旧 head `0111` 的生产等价副本升级后，旧表、视图、函数、权限和业务外键为零。
- `0112` 是不可逆终局迁移，downgrade 明确失败；恢复只允许整库备份。
- 对象清理在任何删除前预检整个清单；hash、大小或引用数任一不一致时零删除。
- 禁止 glob、目录 key、上级路径、前缀递归删除或未核验对象。

## 自动化验证

已执行并通过：

- API 完整 pytest；
- G8 cutover、对象清理与迁移定向测试；
- API Ruff 与 348 个应用源文件 strict mypy；
- 独立 `wealth_quant_data` SDK pytest；
- Web Vitest、ESLint、TypeScript 与 Next.js production build；
- OpenAPI manifest 与 TypeScript 生成类型一致性；
- 旧 route、旧 symbol、旧 import、旧 task、旧 bundle 字符串和旧表负向扫描；
- 桌面与窄屏数据工作区浏览器验收；
- Dashboard/Trading 经目标 Repository/UoW 读取有界数据投影，隔离 SQLite 上
  `/api/v1/dashboard/overview` 返回 200，业务 Session 不直接访问数据平台 ORM。

测试数量随测试清理和后续开发变化，权威结果以本次命令输出及 CI 为准，不把数量作为
契约。

## 发布参数

正式执行前必须按
[G8 切换运行手册](data-module-g8-cutover-runbook.md)填写批准人、120 分钟维护窗口、
40 分钟 RTO、最终旧写入停止后的零数据损失恢复点、80 分钟停止线，以及逐项停止和
回滚条件。

## 未执行事项

- 未进入真实 production 维护模式。
- 未停止真实 production 写入。
- 未执行真实 production 最终增量、迁移、部署或对象删除。
- 未清理一次性迁移工具、临时凭证或临时对象前缀。

这些操作统一属于 `DM-59`，需要新的、明确指向具体环境和制品的生产授权。
