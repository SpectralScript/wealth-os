# 参考资料

类型：契约导航
状态：维护中
最后核验：2026-08-11

本分区保存接口、配置、格式、市场规则和外部技术边界。精确契约必须从 schema、router、迁移、脚本和测试核验，不从计划或档案推断。

## 文档

- [API 参考](api.md)：契约来源、能力分区、通用规则和历史接口隔离。
- [配置参考](configuration.md)：环境文件、核心环境变量、secret 和 Compose 加载规则。
- [市场主数据导入](market-data-import.md)：CSV 字段、示例、幂等和验证。
- [市场规则](market-rules.md)：历史生效规则的分类和消费约束。
- [外部账单事实导入](broker-statement-import.md)：通用 CSV 和遗留供应商文件的只读导入、核验与账本隔离。
- [量化框架与技术边界](quant-frameworks.md)：可复用技术、运行证据、隔离和明确不采用项。
- [GICS 授权分类导入](gics-classification-import.md)：正式授权来源、CSV、PIT 和质量门禁。
- [ETF 持仓与 PCF 导入](etf-holdings-import.md)：实际组合、报告持仓、申赎篮子和穿透优先级。

## 维护规则

- API 变化同步 schema、OpenAPI manifest、Web 类型/client、测试和专题参考。
- 环境变量说明作用域、必填性、默认值、安全级别和生效环境。
- 导入字段说明类型、唯一性、幂等、预览、错误和回滚行为。
- enum、路径、字段、表和参数保留英文原文；解释和错误语义使用中文。
- 动态状态、未来计划、一次性验证结果和已退役方案不得留在本分区。
