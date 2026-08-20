# WealthQuant M6.16 前端消费面收口

类型：迁移关闭后的纠偏切片
状态：已完成（development-only）
最后核验：2026-08-20
权威范围：WealthOS 前端对已退役量化 API、组件、类型和页面状态的消费边界

## 结论

M6.16 已把 WealthOS 前端从旧 Strategy、Signal、Backtest、研究因子发布和
PortfolioOptimization ORM API 上完全解绑。M6.15 的事实归属和发布身份不变；本切片修复的是
前端 mock 曾掩盖的消费契约漂移，不恢复任何 WealthOS 量化技术 writer，也不新增兼容层。

当前消费关系为：

```text
Next.js 页面
  -> 当前 WealthOS OpenAPI
  -> 平台业务 API，或 /api/v1/quant -> QuantGateway -> WealthQuant
```

## 已关闭的消费面

- 标的详情不再读取 `/signals`，只并发读取标的画像和关联新闻；单个已退役接口失败不会再阻断整页。
- 再平衡页不再读取 `/strategies` 或 `/research/factor-models`，不再渲染旧组合优化候选面板；目标来源固定为平台仍拥有的手工目标组合。
- 删除旧组合优化 API client、策略/信号/回测/优化类型，以及只服务于旧研究运行审查、信号和策略生命周期的组件与测试。
- 风险预算仅选择当前内置的 WealthQuant 价格风格与市场 Beta 模型；新模型、回测和制品能力应通过
  `/api/v1/quant` 的稳定 Gateway/Worker 接口形成新的产品消费面，不得接回历史 ORM 路由。

明确退役且禁止重新出现的前端 API 根包括：

```text
/api/v1/strategies
/api/v1/signals
/api/v1/strategy-runs
/api/v1/backtests
/api/v1/portfolio-optimizations
/api/v1/research/factor-models
```

`/api/v1/quant/backtests/vectorbt-screens` 不属于上述旧 `/backtests` 根；它仍由 QuantGateway 提供。

## 持续门禁

`scripts/verify_wealth_os_frontend_api_contract.py` 扫描非测试前端 TypeScript 源码中的
`/api/v1/*` 路径，并与 `apps/api/openapi-schema-manifest.json` 比对。M6.21 已把原来的路径族前缀匹配
升级为完整模板路径段和 HTTP 方法精确匹配；动态参数后的静态后缀也必须一致，helper/request 使用
运行时变量拼装路径会失败关闭。不存在的 operation、上述退役根或已删除旧文件都会使
`./scripts/wealth-os-ci policy` 失败。此门禁独立于 Vitest mock，因此无法再用 mock 掩盖真实路由
已删除的事实。

## 验收

- 前端源码中不存在旧消费根、旧 client、旧组件和旧类型引用。
- 标的详情和再平衡组件测试覆盖当前仍可用的页面数据链。
- `typecheck`、`lint`、Vitest、Next.js build 和全局 policy 通过。
- 浏览器验证受保护页面跳转、登录页渲染和控制台错误状态；涉及登录后的真实数据旅程时必须启动
  WealthOS API，不使用前端 mock 冒充集成验证。

本切片没有执行数据库或对象删除、staging/production 操作、远端 push/tag 或真实发布验证。
