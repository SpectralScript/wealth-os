# API 参考

类型：接口导航
状态：维护中
最后核验：2026-08-18
权威范围：API 版本、契约来源、能力分区、兼容与隔离规则

## 契约来源

API 默认前缀为 `/api/v1`。字段、枚举和响应的最终事实来源依次为：

1. `apps/api/app/api/v1/` 中的 FastAPI router。
2. 对应 Pydantic request/response schema。
3. `apps/api/openapi-schema-manifest.json` 与运行时 `/openapi.json`。
4. Web 领域 client 和契约测试。

本文提供导航和边界，不手工复制完整 OpenAPI。修改接口时必须同步 schema、manifest、Web 类型/client、自动测试和相关专题参考。

## 通用规则

- JSON 字段、路径、枚举和错误 code 使用英文稳定标识。
- 用户可见 `message` 使用中文，并说明影响与恢复动作。
- 时间使用带时区的 ISO 8601；业务日期使用 `YYYY-MM-DD`。
- 金额和精确小数使用字符串或明确 Decimal schema，不使用 JSON 浮点承担权威精度。
- 列表端点必须定义分页、排序、筛选和权限行为。
- 写端点必须定义权限、幂等、审计、并发冲突和失败恢复。
- 长运行返回 Task/ProgramRun 身份，不保持 HTTP 请求等待完成。
- 所有资源按当前用户或明确授权范围隔离。

## 当前能力分区

### 当前平台与数据能力

| 路由组 | 主要模块 | 状态 |
| --- | --- | --- |
| `/auth/*` | 身份与会话 | 当前使用 |
| `/health`、`/system/*` | 健康与诊断 | 当前使用 |
| `/data/*` | 数据资产、来源、运行、质量、快照、发布和查询 | 当前使用 |
| `/settings/*` | 用户设置与部分系统配置 | 当前使用，后续拆分连接契约 |

### 当前业务能力

| 路由组 | 主要模块 | 演进说明 |
| --- | --- | --- |
| `/dashboard/*` | 当前工作台 API 投影 | Web 由 `/home` 消费，后续替换为目标 read model |
| `/markets/*`、`/watchlists/*`、`/news/*` | 市场与研究输入 API | Web 统一从 `/research/projects` 等具体研究工作区消费 |
| `/research/*`、研究运行相关端点 | 研究工作区与运行 | 将补齐项目、证据、假设和结论契约 |
| `/quant/*` | WealthQuant 数据、实验、模型、制品、风险、优化和长任务 Gateway | 新量化技术事实的唯一 Web API |
| `/strategies/*`、`/backtests/*` | 旧策略与回测投影 | 仅历史 GET、暂停/退役等治理；不再创建技术结果 |
| `/portfolios/*`、`/investment-policies/*` | 组合与政策 | 保留并对齐可信组合模型 |
| `/risk/*`、`/risk-budgets/*` | 风险业务治理与历史投影 | RiskCheck/RiskBudget 可写；新技术估计走 `/quant/risk/*` |
| `/reviews/*` | 复盘 | 保留并补齐当时可知信息与改进任务 |
| `/jobs/*`、`/workflows/*` | 旧运行模型 API | 迁移到 Task/ProgramRun；Web 使用 `/tasks/attention` 与 `/tasks/runs` 工作区 |

### 迁移与隔离中的历史能力

以下路由可能仍存在于当前 OpenAPI，但不代表最终 WealthOS 产品支持：

- `/orders/*`
- `/brokers/*`
- `/trading/*`
- 真实 broker submission、cancel、live admission 或 credential 端点
- 与 QMT、PTrade、IBKR、Futu 实时连接或写入有关的端点

生产环境不得启用券商写接口、自动下单或真实交易调度。未来应按开发路线建立门禁、迁移只读历史事实并退役写路径。

`/broker-statement-imports/*` 中的通用或供应商格式端点只用于离线、只读历史事实导入；其契约见[外部账单事实导入](broker-statement-import.md)。

## 错误契约

错误响应至少应包含：

```json
{
  "code": "stable_machine_code",
  "message": "面向用户的中文说明",
  "details": {},
  "correlation_id": "..."
}
```

验证错误应能定位字段；冲突应返回当前版本或恢复建议；程序失败应关联 Task/ProgramRun，而不是向用户暴露内部堆栈。

## 版本与兼容

- 兼容只用于给调用方迁移时间，必须有替代端点、观察期和删除任务。
- 不允许无限期 facade、dual-read 或 dual-write。
- 状态或金额语义变化应引入新 schema/version，而不是复用旧字段改变含义。
- 已归档的旧 API 长文仅供追溯，不能作为当前调用依据。

## 修改检查清单

1. 更新 router 与 Pydantic schema。
2. 更新应用用例、权限、审计和幂等测试。
3. 更新 OpenAPI manifest。
4. 更新 Web 类型、领域 client 和 mock/fixture。
5. 更新本文的能力分区或专题参考。
6. 核验券商写入、AI 直接落事实和跨域事实复制门禁。
