# 运维手册

类型：运维导航
状态：维护中
最后核验：2026-08-18

本分区面向数据运行、部署、发布、备份、恢复和专项事实导入。券商登录、凭证托管、券商写接口和自动下单不属于 WealthOS 运维范围。

## 当前手册

- [数据平台运行](data-platform.md)：外部来源控制面、WealthQuant L1—L4 Snapshot、结构化构建、有界读取和排障。
- [部署](deployment.md)：Compose 拓扑、镜像、staging/production 发布和故障处理。
- [发布验收](release-validation.md)：迁移、配置、健康检查、路由冒烟和发布准入。
- [备份与恢复](backup-recovery.md)：PostgreSQL、对象存储及恢复演练。
- [WealthQuant 迁移生产只读盘点](wealth-quant-migration-readonly-inventory.md)：M6.1 的专用只读身份、数据库/对象 inventory、writer 观察和证据验收。
- [WealthQuant 能力级 shadow 与切换](wealth-quant-capability-cutover.md)：按单项能力采样、审批、切换、观察和显式回滚；M6.1 未完成时禁止 production cutover。
- [WealthQuant 旧实现与数据退役](wealth-quant-retirement.md)：M6.5 绿地完成状态、保留边界和首次非开发部署的重新盘点顺序。
- [公司行动与复权](corporate-actions.md)：登记日权益、账本入账、raw/qfq/hfq 口径和异常处理。
- [IBKR Flex 历史事实导入](ibkr-flex-corporate-actions.md)：仅处理用户已离线导出的历史文件。
- [富途 OpenD 历史事实导入](futu-opend-cash-dividends.md)：仅处理用户已离线导出的历史文件。

券商凭证、QMT/PTrade 实盘、IBKR 实时连接与自动换汇方案已经从当前资料删除，不得用于当前部署或恢复实现。

## 标准运维闭环

```text
验证候选版本
  -> 生成不可变制品
  -> 建立可恢复备份
  -> 在副本执行迁移 dry-run
  -> 发布应用
  -> 健康检查和核心旅程冒烟
  -> 记录版本、备份、结果和残余风险
```

## 通用安全规则

- 使用 `./scripts/wealth-os`，不手工拼接 Compose 文件。
- staging/production 使用权限受限的真实 env file，不使用示例 secret。
- production 迁移前必须建立适用备份；恢复默认进入隔离环境。
- 发布、恢复、覆盖和删除必须有明确目标、预览、停止条件和授权。
- 所有券商写开关、connector、凭证和自动交易调度保持不可用。
- AI 外部连接未明确配置隐私范围时保持禁用。
- 失败时保留日志、容器、卷、镜像和任务现场，不盲目清理或回滚数据库。

环境变量见[配置参考](../reference/configuration.md)，当前运维缺口见[当前状态](../project/status.md)。
