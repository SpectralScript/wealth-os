# 当前状态

类型：项目状态
状态：维护中
最后核验：2026-07-15
权威范围：当前实现成熟度、进行中工作、已知缺口与接手信息

## 状态摘要

| 维度 | 状态 | 说明 |
| --- | --- | --- |
| 工程基础 | 已建立 | monorepo、API、Web、迁移、测试、Compose、CI 与运维脚本 |
| 数据基础 | 可用并持续增强 | 市场主数据、行情、DataHub、TuShare/AKShare、质量与血缘 |
| 研究流程 | 可用并持续增强 | 自选股、新闻、策略、信号、回测、研究工作台 |
| 交易流程 | L2 可用 | 组合、风控、订单草稿、人工批准、simulated/paper 安全路径 |
| 复盘流程 | 基础可用 | 日度、单笔、错误、月度、绩效和归因 |
| 用户任务编排 | P0 已完成，P1 持续增强 | 今日总览推导当前任务；研究、交易和复盘已建立决策来源与返回主流程入口 |
| 生产运行 | 基线已建立 | 四环境 Compose、Caddy、监控 profile、备份恢复脚本 |
| 真实自动交易 | 未开放 | 缺少凭证加密、真实 adapter、账户与订单同步、运营审批 |

## 当前用户路径

认证后主要工作区：

- 数据：`/data`、`/data/items`、`/data/items/[itemCode]`、`/data/sources`、`/data/sources/[providerCode]`、`/data/runs`。
- 研究：`/research`、`/research/[workspace]`，以及行情、证券、自选股、新闻、策略、回测页面。
- 交易：`/trading`、`/trading/[workspace]`，以及组合、风控、订单与券商页面。
- 复盘：`/reviews`、`/reviews/[workspace]`、`/performance`。
- 设置：`/settings`、`/settings/[workspace]`、`/settings/sessions` 与系统状态。

旧的单点页面仍可能作为兼容入口存在；是否重定向以实际 Next.js route 为准。

## 已稳定的关键能力

- 用户、角色、JWT、refresh session 与审计日志。
- 市场、交易所、证券、交易日历、交易时段和历史生效规则。
- 日 K、数据导入、质量检查、证券画像和数据新鲜度。
- DataHub provider catalog、配置、健康检查、data item、source selection、job、raw snapshot、adapter、quality issue 与 lineage。
- 自选股、新闻、策略版本、信号、研究回测和结果报告。
- 组合、账户、持仓、现金、风险检查、订单计划、模拟成交和复盘。
- 空库用户可从今日总览初始化模拟投资账本；该动作不会连接券商或开放实盘。
- 今日总览以六阶段状态机串联数据、账本、研究、计划与风控、执行和复盘。
- 研究信号可携带来源进入交易计划，成交可深链进入复盘；交易记录和单笔复盘展示来源信号、计划与执行证据。
- 数据、研究、交易和复盘工作区均可返回今日任务；研究长操作具有统一运行态、互斥保护和数据依赖恢复入口。
- `BrokerAdapter`、paper 路径、安全开关、紧急停止和真实交易总开关。
- development/test/staging/production 统一 Compose CLI。

## 进行中的工作

当前工作树包含尚未形成稳定发布基线的 Python 策略源码、即时回测和参数扫描增强，以及对应研究中心和 API client 变化。其接口可能在合并前调整，因此：

- 只能在研究环境运行，不应视为受信任插件或生产执行器。
- 完成前需验证执行隔离、资源限制、数据依赖、错误映射、迁移、API 契约和前端交互。
- 稳定后同步更新[API 参考](../reference/api.md)、[测试指南](../development/testing.md)和本状态页。

## 已知缺口

### 数据与研究

- 独立 scheduler/worker 与大规模任务治理尚未完成。
- 数据同步、风控和订单等跨页面长任务尚未形成统一的服务端持久化进度与恢复机制。
- 公告原文、宏观、资金流、行业和海外数据项仍需系统接入。
- LLM Gateway、prompt 版本、成本控制和结果审核尚未实现。
- Python 研究执行的安全隔离和资源治理仍需明确。

### 交易与安全

- 真实券商 SDK/production adapter 未实现。
- 真实券商凭证加密、脱敏、轮换未实现。
- 真实账户、现金、持仓和订单状态同步未实现。
- 小资金实盘的审批、演练、故障处置和运营流程未建立。

### 运维

- 备份 manifest 尚未聚合到系统状态页。
- 恢复演练记录需要形成稳定留存机制。
- staging/production 的真实环境、registry 和监控告警仍需按部署现场验收。

## 接手检查

从仓库根目录执行：

```bash
git status --short --branch
git log --oneline --decorate -8
./scripts/wealth-quant development config
```

若工作区存在未提交内容，先确认归属，不回退或覆盖用户改动。然后依次阅读：

1. [产品边界](../overview/product-boundaries.md)
2. [系统架构](../overview/system-architecture.md)
3. 本文
4. [路线图](roadmap.md)
5. 当前任务对应的运行手册或参考文档
6. [测试指南](../development/testing.md)

## 状态更新标准

能力只有在代码、迁移、测试、操作说明和安全边界一致后才能从“进行中”改为“已稳定”。测试通过但缺少迁移、恢复或权限控制时，不得仅凭页面可用宣称完成。
