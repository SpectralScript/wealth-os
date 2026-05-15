# 开发交接状态

更新时间：2026-05-15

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
docs/superpowers/plans/2026-05-14-milestone-2-csv-import.md
docs/market_master_csv.md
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
4eae733 feat: enhance market master data pages
4b162af feat: enhance market list APIs
0e70e7f docs: refresh development handoff state
6e460b9 docs: document market CSV import workflow
3b0c739 feat: add market CSV import command
ee09533 feat: add market CSV import service
25d42d2 docs: document market master data milestone
c33bf84 feat: add market master data views
bff8080 feat: seed reference markets
505c5c1 feat: expose market master data APIs
```

当前工作区最后确认是干净状态：

```text
git status --short
# 无输出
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

M2 第二切片已完成：

```text
市场主数据模型
Alembic migration
市场、交易所、证券、交易日历、交易时段、市场规则基础表结构
市场规则支持 rule_code、effective_from、effective_to、rules JSON
后端模型测试
市场规则按交易日期选择服务
交易日历开闭市服务
市场、日历、交易时段、规则、证券列表、证券详情只读 API
证券列表 API 支持 limit / offset 分页和 sort 排序
交易日历 API 支持 month=YYYY-MM 按月份查询
规则 API 支持 rule_code / exchange 过滤
非生产环境 A 股和港股参考数据种子端点
认证后市场主数据页面
认证后证券列表和证券详情页面
认证后证券列表支持分页、排序和 URL 筛选状态保持
认证后市场页面支持交易日历月份查看和规则筛选查看
幂等 CSV 导入服务
CSV 导入 CLI：python -m app.cli.market_import --input-dir <dir>
CSV 格式文档：docs/market_master_csv.md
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

最近一次 M2 前端增强切片收口后已通过：

```bash
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260513_0001
uv run alembic upgrade head
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

测试规模：

```text
API pytest：30 passed
Web vitest：15 passed
```

浏览器冒烟：

```text
本地启动 FastAPI 与 Next.js 后，用临时测试账号登录。
已验证 /instruments 可显示证券列表、每页数量、排序控件和分页控件。
已验证 /instruments 选择“代码降序”后 URL 保持 ?sort=-symbol，列表按代码降序刷新。
已验证 /markets 可显示 CN/HK、交易所、交易时段、生效规则和市场明细查询。
已验证 /markets 通过 month=2026-05 显示 2026-05-14 开市、2026-05-15 休市。
已验证 /markets 规则交易所筛选为 SSE 后显示空态。
```

## 下一步建议

继续 M2：市场与证券主数据后续切片。

优先顺序：

1. CSV 导入增强

```text
增加示例 CSV fixture
增加 dry-run 或更细粒度导入摘要
按需要补充字段级错误行号
```

2. 前端 M2 体验继续打磨

```text
证券列表总数或 has_next 元数据，避免仅用当前页长度判断下一页
市场明细查询状态写入 URL
可选：开发环境一键 seed 或导入入口
```

3. 测试重点

```text
同一市场同一证券 symbol 唯一
CSV 导入幂等
分页和排序
前端月份查询和规则筛选
生产环境 seed 端点返回 404
API OpenAPI 仍保持开发者英文说明
前端展示字段保持中文
```

## 注意事项

```text
不要把市场规则写死在策略逻辑里。
不要把 DataProvider 调用写进策略里。
不要把开发者契约字段改成中文。
不要让前端直接展示英文错误 detail。
不要在脏工作区上继续大改；先确认 git status。
```
