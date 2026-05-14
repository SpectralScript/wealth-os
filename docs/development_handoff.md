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
6e460b9 docs: document market CSV import workflow
3b0c739 feat: add market CSV import command
ee09533 feat: add market CSV import service
25d42d2 docs: document market master data milestone
c33bf84 feat: add market master data views
bff8080 feat: seed reference markets
505c5c1 feat: expose market master data APIs
a279299 feat: add market rule lookup service
8d18ae2 docs: add development handoff state
5e76f9b chore: localize user-facing text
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
非生产环境 A 股和港股参考数据种子端点
认证后市场主数据页面
认证后证券列表和证券详情页面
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

最近一次 M2 CSV 导入切片收口后已通过：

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
docker compose -f compose.dev.yml config
git diff --check
```

测试规模：

```text
API pytest：27 passed
Web vitest：13 passed
```

浏览器冒烟：

```text
本地启动 FastAPI 与 Next.js 后，用 Chrome 登录测试账号。
已验证 /markets 可显示 CN/HK、交易所、交易时段和生效规则。
已验证 /instruments 可按 Tencent 过滤。
已验证 /instruments/HK/00700.HK 可显示证券、市场和交易所详情。
```

## 下一步建议

继续 M2：市场与证券主数据后续切片。

优先顺序：

1. API 列表能力增强

```text
证券列表分页
证券列表排序
交易日历分页或按月份查询
规则按 rule_code / exchange 过滤
```

2. 前端 M2 页面增强

```text
市场交易日历只读查看页或市场详情 tab
规则按日期切换查看
证券列表分页和市场筛选状态保持
可选：开发环境一键 seed 或导入入口
```

3. CSV 导入增强

```text
增加示例 CSV fixture
增加 dry-run 或更细粒度导入摘要
按需要补充字段级错误行号
```

4. 测试重点

```text
同一市场同一证券 symbol 唯一
CSV 导入幂等
分页和排序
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
