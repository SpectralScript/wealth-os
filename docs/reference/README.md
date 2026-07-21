# 参考资料

类型：契约导航
状态：维护中
最后核验：2026-07-17

本分区保存机器接口、数据格式和外部技术集成边界。实现契约必须从 schema、router、迁移、脚本或配置核对，不从路线图推断。

## 文档

- [API 参考](api.md)：`/api/v1` 路由、认证、领域端点和关键约束。
- [配置参考](configuration.md)：环境文件、核心环境变量、secret 和 Compose 加载规则。
- [市场主数据导入](market-data-import.md)：CSV 文件、字段、示例与验证。
- [市场规则](market-rules.md)：历史生效规则的分类与消费约束。
- [券商账单与公司行动实际结果导入](broker-statement-import.md)：通用 CSV、遗留 IBKR/Futu 离线文件入口、逐日守恒、审查和账本隔离；不代表真实交易支持。
- [量化框架与技术选型](quant-frameworks.md)：主流平台借鉴、框架复用深度、依赖矩阵和明确不采用项。
- [GICS 授权分类导入](gics-classification-import.md)：正式授权来源、CSV 契约、point-in-time 语义和质量门禁。
- [ETF 正式持仓与 PCF 导入](etf-holdings-import.md)：实际组合、定期报告、申赎篮子、质量门禁和穿透优先级。

## 契约维护规则

- 新增或修改 API 时同步 Pydantic schema、前端类型、API client、测试和本文档。
- 新增环境变量时说明作用域、是否必填、默认值、安全级别和生效阶段。
- 新增导入字段时说明类型、必填性、唯一性、幂等与错误行为。
- enum、路径、字段名、表名和命令参数保持英文原文；解释和错误语义使用中文。
- 动态状态、未来计划和一次性验证结果不得写入参考资料。
