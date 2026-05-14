# 开发交接状态

更新时间：2026-05-14

## 新会话启动指令

新会话开始后，建议先执行：

```bash
git status --short
git branch --show-current
git log --oneline -8
```

然后阅读本文件，以及：

```text
docs/technical_design.md
docs/implementation_plan.md
docs/superpowers/plans/2026-05-14-milestone-2-market-master-data.md
```

## 当前 Git 状态

当前开发分支：

```text
codex/milestone-2-market-data
```

本地分支命名已统一为 `codex/...`：

```text
codex/milestone-0-foundation
codex/milestone-1-auth-layout
codex/milestone-2-market-data
main
```

最近提交：

```text
5e76f9b chore: localize user-facing text
8485783 feat: add market master data models
9546745 chore: normalize shadcn ui foundation
59fd84c docs: translate project documentation to chinese
15baee4 docs: plan milestone 2 market master data
ea0a66e feat: implement milestone 1 auth and session foundation
3af890c feat: scaffold milestone 0 foundation
b762dbb Initial commit
```

## 已完成内容

M0 已完成：

```text
monorepo 基础结构
Next.js 前端基础
FastAPI 后端基础
Docker Compose 开发环境
PostgreSQL / Redis 基础服务配置
健康检查
基础测试与 CI 结构
```

M1 已完成：

```text
注册、登录、退出登录
JWT access token
refresh token 会话轮换
受保护路由强制跳转
设备/会话管理 UI
前端会话状态管理
审计日志基础
桌面端/移动端基础布局
```

M2 已开始：

```text
市场主数据模型
Alembic migration
市场、交易所、证券、交易日历、交易时段、市场规则基础表结构
市场规则支持 rule_code、effective_from、effective_to、rules JSON
后端模型测试
```

## 中文化边界约定

文档：

```text
项目文档统一使用中文。
未来新增 docs/ 内容也默认使用中文。
```

前端：

```text
前端界面、按钮、导航、错误提示、会话管理、驾驶舱文案使用中文。
```

后端与 API：

```text
内部/开发者契约保持英文：
- 路径
- 字段名
- enum/code 值
- OpenAPI title、tags、summary、description
- schema 字段说明
- 服务名
- action code
- 内部角色 name

前端可直接展示的字段使用中文：
- message
- status_text
- display_name
- role_names
```

示例：

```json
{
  "status": "OK",
  "status_text": "正常",
  "roles": ["admin"],
  "role_names": ["管理员"]
}
```

## 最近一次完整验证

最近一次中文化与边界收口后已通过：

```bash
uv run pytest -q
uv run ruff check .
uv run mypy app
npm run test --workspace web
npm run typecheck --workspace web
npm run lint --workspace web
npm run build --workspace web
git diff --check
```

## 下一步建议

继续 M2：市场与证券主数据。

优先顺序：

1. 后端 API schema

```text
MarketRead
ExchangeRead
InstrumentRead
MarketCalendarRead
MarketSessionRead
MarketRuleRead
```

2. 后端 repository/service

```text
按市场代码查询 market
列出 markets
列出 exchanges
查询 instruments
按 market/symbol 查证券详情
按 market/date range 查交易日历
按 market/date 查生效市场规则
```

3. 后端路由

```text
GET /api/v1/markets
GET /api/v1/markets/{market_code}
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
GET /api/v1/instruments/{market_code}/{symbol}
```

4. 测试重点

```text
市场规则按生效日期筛选
同一市场同一证券 symbol 唯一
交易日历按日期范围返回
证券详情包含市场与交易所信息
API OpenAPI 仍保持开发者英文说明
前端展示字段保持中文
```

5. 前端 M2 页面

```text
市场列表页
证券列表页
证券详情基础页
市场规则只读查看
交易日历只读查看
所有界面文案中文
```

## 注意事项

```text
不要把市场规则写死在策略逻辑里。
不要把 DataProvider 调用写进策略里。
不要把开发者契约字段改成中文。
不要让前端直接展示英文错误 detail。
不要在脏工作区上继续大改；先确认 git status。
```
