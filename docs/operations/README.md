# 运维手册

类型：运维导航
状态：维护中
最后核验：2026-07-20

本分区面向数据运行、staging/production 发布、备份恢复和发布验收。本地开发与代码测试已独立到[开发指南](../development/README.md)。

## 文档

- [DataHub 运行手册](datahub.md)：数据源配置、A 股启动、任务执行、数据落库和排障。
- [部署手册](deployment.md)：Compose 部署拓扑、镜像、staging/production 发布和故障处理。
- [发布验收](release-validation.md)：迁移、配置、健康检查、路由冒烟和发布准入。
- [备份与恢复](backup-recovery.md)：PostgreSQL、ClickHouse、MinIO 与恢复演练。
- [券商凭证运行手册](broker-credentials.md)：券商凭证录入、信封加密、主密钥轮换、吊销和失钥处置。
- [IBKR Connector 与有限实盘准入](ibkr-connector.md)：Client Portal Gateway、只读快照、影子运行、账户级 L2 准入和故障处置。
- [IBKR 真实换汇与结算对账](broker-fx-conversions.md)：多币种子账户、换汇提交、人工警告确认、CASH 成交与 settled cash 双重核验。
- [IBKR Flex 公司行动导入](ibkr-flex-corporate-actions.md)：Activity Flex Query 字段、XML/分段 CSV、ActionID 关联、金额映射与失败恢复。
- [富途 OpenD 现金股息导入](futu-opend-cash-dividends.md)：账户资金流水导出、cashflow ID 显式选择、entitlement 绑定和失败恢复。
- [公司行动与复权](corporate-actions.md)：登记日权益、模拟账本入账、券商预期、raw/qfq/hfq 口径和异常处置。

## 运维闭环

```text
验证候选版本
  -> 生成不可变镜像
  -> 备份现有数据
  -> 启动依赖并迁移
  -> 发布应用
  -> 健康检查和路由冒烟
  -> 记录版本、备份与残余风险
```

## 通用安全规则

- 默认使用 `./scripts/wealth-quant`，不手工拼接 Compose 文件。
- staging/production 必须使用真实、权限受限的 env file。
- production 迁移前必须有适用备份；恢复默认进入隔离数据库。
- 真实交易开关保持关闭；部署成功不代表允许实盘。
- 失败时保留容器、日志、卷和镜像现场，不盲目执行 `down` 或数据库回滚。

环境变量和契约见[配置参考](../reference/configuration.md)，当前运维缺口见[当前状态](../project/status.md)。
