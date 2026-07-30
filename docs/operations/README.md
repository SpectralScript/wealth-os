# 运维手册

类型：运维导航
状态：维护中
最后核验：2026-07-30

本分区面向数据运行、staging/production 发布、备份恢复和发布验收。本地开发与代码测试已独立到[开发指南](../development/README.md)。

## 文档

- [数据平台运行手册](data-platform.md)：资产、来源、自动化、运行、质量、Snapshot/Release、查询和排障。
- [部署手册](deployment.md)：Compose 部署拓扑、镜像、staging/production 发布和故障处理。
- [发布验收](release-validation.md)：迁移、配置、健康检查、路由冒烟和发布准入。
- [备份与恢复](backup-recovery.md)：PostgreSQL、ClickHouse、MinIO 与恢复演练。
- [券商凭证运行手册](broker-credentials.md)：券商凭证录入、信封加密、主密钥轮换、吊销和失钥处置。
- [QMT（miniQMT）与 PTrade 真实交易接入边界](qmt-ptrade-connectors.md)：唯一支持白名单、connector 隔离、影子运行和生产准入。
- [公司行动与复权](corporate-actions.md)：登记日权益、模拟账本入账、券商预期、raw/qfq/hfq 口径和异常处置。

[IBKR Connector](ibkr-connector.md)与[IBKR 真实换汇](broker-fx-conversions.md)只保留停止支持说明。
[IBKR Flex](ibkr-flex-corporate-actions.md)、[富途 OpenD](futu-opend-cash-dividends.md)等文件导入文档仅服务遗留历史事实迁移，不代表实时账户、订单或真实交易支持。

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
- production 只允许 QMT（miniQMT）或 PTrade connection；其它 broker type、connector profile 和写入 adapter 一律阻断。
- 失败时保留容器、日志、卷和镜像现场，不盲目执行 `down` 或数据库回滚。

环境变量和契约见[配置参考](../reference/configuration.md)，当前运维缺口见[当前状态](../project/status.md)。
