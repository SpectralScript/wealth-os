# 领域模型

类型：稳定设计
状态：维护中
最后核验：2026-07-14
权威范围：领域划分、核心对象、对象关系与业务不变量

## 领域地图

| 领域 | 核心对象 | 上游 | 下游 |
| --- | --- | --- | --- |
| 身份与审计 | `User`、`Role`、`LoginSession`、`AuditLog` | 用户认证 | 所有受保护动作 |
| 市场规则 | `Market`、`Exchange`、`Instrument`、`MarketRule` | 交易所与维护数据 | 行情、策略、回测、风控、订单 |
| DataHub | provider、data item、job、snapshot、quality、lineage | 外部数据源 | 研究与交易事实 |
| 研究 | 自选股、证券画像、新闻、策略、信号 | DataHub、市场规则 | 回测、组合决策 |
| 回测 | `BacktestRun`、equity、trade、report | 策略版本、历史数据 | 策略评估 |
| 组合与风控 | `Portfolio`、`Account`、`Position`、`RiskCheck` | 行情、规则、用户输入 | 订单计划 |
| 订单与券商 | `OrderPlan`、`Order`、`Trade`、`BrokerAdapter` | 风控、人工批准 | 持仓、绩效、复盘 |
| 复盘 | daily/trade/mistake/monthly review、performance | 订单与组合事实 | 后续研究和纪律改进 |

## 核心业务链

### 数据成为可用事实

```text
DataProvider
  -> DataJob
  -> RawSnapshot
  -> Adapter
  -> 业务表 / DataItemRecord
  -> QualityIssue
  -> LineageEvent
```

不变量：每次写入都应知道来源、任务、时间范围和转换方式；质量失败不应静默伪装为成功。

### 策略成为研究证据

```text
Strategy
  -> StrategyVersion(source + parameters + data_items)
  -> StrategyRun / Signal
  -> BacktestRun
  -> Equity + Trades + Metrics
```

不变量：策略版本不可用名称代替；相同版本、数据、规则、费用和滑点应能复现结果。Python 策略源码属于受控研究输入，不是可信任的生产插件。

### 决策成为订单

```text
Portfolio + Account + Position
  -> OrderPlan(draft)
  -> RiskCheck(PASS | WARN | BLOCK)
  -> approved / rejected
  -> BrokerSafetyCheck
  -> Order
  -> Trade
```

不变量：`BLOCK` 不可批准，`WARN` 必须记录原因；批准与提交必须幂等；非模拟订单必须通过全局与作用域安全门。

### 执行成为学习

```text
Trade + Position + CashMovement
  -> PerformanceDaily
  -> attribution
  -> TradeReview / DailyReview / MistakeReview / MonthlyReview
  -> 下一轮研究与纪律调整
```

不变量：复盘引用实际事实，不以事后叙述覆盖原始交易记录。

## 状态机边界

订单计划的主路径：

```text
draft -> risk_checked -> approved -> submitted -> filled
   \          \             \
    -> rejected / blocked / failed
```

状态变化必须由领域服务执行并写审计。页面只发起动作和展示结果，不自行推断或伪造状态。

## 关键规则归属

| 规则 | 正确归属 | 禁止归属 |
| --- | --- | --- |
| 交易日、时段、手数、tick、涨跌幅 | 版本化 `MarketRule` | 策略或页面常量 |
| 数据源选择与质量 | DataHub | 单个页面临时逻辑 |
| 策略参数和依赖数据 | `StrategyVersion` | 运行脚本外部口头约定 |
| 风控判定 | risk engine / service | 前端按钮逻辑 |
| 订单状态 | order state machine | 路由或页面直接赋值 |
| 券商差异 | `BrokerAdapter` | 核心订单服务分支散落 |
| 用户可见交互 | feature + UI component | 基础组件内嵌业务状态 |

## 模型演进

- 数据结构变化必须通过 Alembic 迁移，不依赖运行时自动建表替代正式迁移。
- 请求/响应 schema、前端类型、API 文档和测试必须同步。
- 新状态或枚举要明确迁移兼容、未知值处理和 UI 展示。
- 删除字段前先确认历史审计、回测复现和外部导入是否依赖。

运行时组件关系见[系统架构](system-architecture.md)，API 契约见[API 参考](../reference/api.md)。
