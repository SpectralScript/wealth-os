# WealthQuant 当前大版本总结

更新时间：2026-05-17
当前范围：M0-M12
当前版本目标：`v0.13.0` 小资金实盘准备态

本文件是当前大版本的事实摘要。历史执行细节保留在 `docs/superpowers/plans/`，不再在本文件重复展开。

## 版本含义

```text
v0.1.0   M0  工程基础
v0.2.0   M1  登录注册和基础布局
v0.3.0   M2  市场和证券主数据
v0.4.0   M3  行情数据接入
v0.5.0   M4  自选股和股票画像
v0.6.0   M5  新闻公告雷达
v0.7.0   M6  策略和信号
v0.8.0   M7  回测
v0.9.0   M8  组合和风控
v0.10.0  M9  订单模拟
v0.11.0  M10 生产部署基线
v0.12.0  M11 复盘和收益归因
v0.13.0  M12 小资金实盘准备
```

`v0.13.0` 的含义是“实盘准备闭环已具备基础安全边界”，不代表真实券商下单已开放。发布前需要确认标签指向包含本次收口修复和文档整理的最终提交。

## 当前完成定义

当前大版本应满足：

- API、Web 和生产构建可验证。
- Alembic 迁移可从空库升级到最新版本，最新迁移可回滚并重新升级。
- API schema、前端类型和文档反映当前行为。
- 前端 UI 开发必须遵循 [前端 UI 开发规范](frontend_ui_guidelines.md)，默认优先使用 shadcn-ui 组件体系，通用组件沉淀在 `apps/web/src/components/ui`。
- 交易相关操作有风控、人工确认和审计记录。
- 非模拟券商提交默认关闭，并受安全门和紧急停止约束。
- README、架构、API、测试、部署和交接文档互相一致。

当前仍不包含：

- 真实券商 SDK。
- 真实券商凭证加密存储。
- 真实账户、现金和持仓同步。
- 真实订单状态同步。
- 可运营的生产实盘下单流程。

## M0-M12 总结

### M0 工程基础

已完成 monorepo、Next.js Web、FastAPI API、Docker Compose 开发服务、健康检查、基础 CI 和项目文档骨架。

### M1 登录注册和基础布局

已完成用户、角色、会话、审计日志、密码哈希、JWT access token、refresh token 轮换、登录注册页面、受保护路由、设备会话管理和认证后应用外壳。

### M2 市场和证券主数据

已完成市场、交易所、证券、交易日历、交易时段和市场规则模型；支持按交易日期选择有效规则；提供只读 API、开发 seed、CSV 幂等导入 CLI、市场页、证券列表和证券详情。

### M3 行情数据

已完成 `DataProvider` 协议、CSV 日 K provider、导入任务、日 K 存储、数据质量检查、导入 CLI、行情只读 API 和行情数据页面。当前使用 PostgreSQL 开发 fallback，后续可接 ClickHouse。

### M4 自选股和股票画像

已完成自选股列表和条目 CRUD、用户隔离、股票画像聚合 API、证券详情最近日 K、关联新闻摘要、策略信号摘要和移动端基础冒烟。

### M5 新闻公告雷达

已完成新闻公告模型、CSV 导入、去重、关联证券、只读 API、新闻雷达页面和证券详情新闻摘要。

### M6 策略和信号

已完成策略、策略版本、因子定义、策略运行和信号模型；提供 `simple_momentum` 和 `mean_reversion` 内置策略；支持信号生成服务、CLI、API、策略中心、证券详情和驾驶舱信号摘要。

### M7 回测

已完成研究回测引擎、回测运行模型、权益曲线、交易明细、报告指标、回测 API、CLI 和回测中心页面。M7 不生成订单草稿，不接真实券商。

### M8 组合和风控

已完成组合、账户、现金、持仓、现金流水、风险规则和风险结果模型；支持组合摘要、持仓查询、现金检查风控、风控 API、组合页面和风控页面。

### M9 订单草稿和模拟交易

已完成订单草稿、订单、成交模型和状态机；订单草稿先风控再人工确认；`BLOCK` 不可批准，`WARN` 必须填写说明；支持幂等提交、模拟成交、现金/持仓同步和订单中心页面。

### M10 生产部署基线

已完成生产 Dockerfile、生产 Compose、Caddy 反代、备份和恢复脚本、健康检查脚本、Prometheus/Grafana 配置、系统状态 API 和部署 workflow。默认公网入口只发布 Caddy，数据库和监控服务不直接暴露公网。

### M11 复盘和收益归因

已完成每日复盘、单笔复盘、错误复盘、月度复盘、日度绩效和收益归因；提供复盘 API、复盘中心、收益归因页面和月报生成入口。复盘页已修复成交列表刷新后的 stale trade 选择问题。

### M12 券商适配和小资金实盘准备

已完成券商连接、凭证密文引用、安全开关存储、`BrokerAdapter` 合约、`PaperBrokerAdapter`、实盘安全门、订单提交接入安全门、Broker 状态 API、安全开关 API 和券商状态页面。

M12 的安全边界：

- `BROKER_LIVE_TRADING_ENABLED` 默认关闭。
- `broker_type=simulated` 保持 M9 模拟路径。
- `broker_type=paper` 走 paper adapter 和安全门。
- 安全开关更新需要 `admin` 或 `trader` 角色。
- `scope_type` 仅支持 `global`、`portfolio`、`adapter`。
- `switch_code` 当前仅支持 `emergency_stop`。
- 订单创建和批准输入已收紧枚举和空值校验。

## 当前 API 和页面范围

业务 API 以 `/api/v1` 为前缀，覆盖：

- auth
- markets / instruments
- market-data
- watchlists
- news
- strategies / signals
- backtests
- portfolios
- risk
- orders
- brokers
- reviews
- system

认证后 Web 页面覆盖：

- `/dashboard`
- `/markets`
- `/instruments`
- `/market-data`
- `/watchlists`
- `/news`
- `/strategies`
- `/backtests`
- `/portfolio`
- `/risk`
- `/orders`
- `/performance`
- `/reviews`
- `/brokers`
- `/system`
- `/settings/sessions`

## 前端 UI 开发约定

未来新增或重构前端页面时，必须优先遵循 [前端 UI 开发规范](frontend_ui_guidelines.md)，默认使用 shadcn-ui 作为基础组件体系。

- 先复用 `apps/web/src/components/ui` 已安装组件，常见按钮、表单、状态标签、提示、表格和分隔线不重复手写样式。
- 需要新增通用组件时，优先通过 `npx shadcn@latest add <component>` 引入官方组件源码，并检查生成文件是否符合项目别名、主题 token 和现有组合方式。
- 页面组合优先使用 `Button`、`Card`、`Input`、`Field`、`FieldLabel`、`Alert`、`Badge`、`Select`、`Table`、`Textarea`、`Separator` 等组件。
- 业务页面不要直接书写原生 `<button>`、`<input>`、`<select>`、`<textarea>`、`<table>`、`<label>`；这些只应存在于 `components/ui` 基础组件内部。
- 样式扩展应优先使用 `bg-background`、`text-muted-foreground`、`border-border`、`bg-primary` 等语义 token；仅在业务确有需要时补充新的主题 token。
- 复杂表单、弹层、菜单、空状态、加载态和图表等能力，应先评估 shadcn-ui 官方组件或现有 `components/ui` 是否可组合实现。

## 当前验证基线

最近一次收口验证命令：

```bash
uv run --project apps/api pytest -q
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

最近一次结果：

```text
API pytest：195 passed
API ruff：All checks passed
API mypy：92 source files passed
Web lint：passed
Web typecheck：passed
Web Vitest：20 files / 64 tests passed
Web build：passed
git diff --check：passed
```

## 下一阶段建议

优先级从高到低：

1. 提交本次收口修复和文档整理，重新确认 `v0.13.0` 标签指向最终提交。
2. 为真实券商能力创建新分支，不在当前准备态中直接混入生产下单。
3. 先实现凭证加密存储和 mock/sandbox adapter 合约测试。
4. 再实现账户、现金、持仓和订单状态的只读同步。
5. 最后设计实盘权限、开关运营流程、备份 manifest 和生产演练记录。
