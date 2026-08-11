# 运维手册

类型：运维导航
状态：维护中
最后核验：2026-08-11

本分区面向数据运行、部署、发布、备份、恢复和专项事实导入。券商登录、凭证托管、券商写接口和自动下单不属于 WealthOS 运维范围。

## 当前手册

- [数据平台运行](data-platform.md)：数据资产、来源、自动化、运行、质量、Snapshot/Release、查询和排障。
- [部署](deployment.md)：Compose 拓扑、镜像、staging/production 发布和故障处理。
- [发布验收](release-validation.md)：迁移、配置、健康检查、路由冒烟和发布准入。
- [备份与恢复](backup-recovery.md)：PostgreSQL、对象存储及恢复演练。
- [公司行动与复权](corporate-actions.md)：登记日权益、账本入账、raw/qfq/hfq 口径和异常处理。
- [IBKR Flex 历史事实导入](ibkr-flex-corporate-actions.md)：仅处理用户已离线导出的历史文件。
- [富途 OpenD 历史事实导入](futu-opend-cash-dividends.md)：仅处理用户已离线导出的历史文件。

券商凭证、QMT/PTrade 实盘、IBKR 实时连接与换汇方案已经移入[WealthQuant 阶段档案](../archive/wealthquant/README.md)，不得用于当前部署。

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
