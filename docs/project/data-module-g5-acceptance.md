# 数据模块 G5 图形化验收记录

## 验收信息

- 日期：2026-07-30
- 环境：本地 `development` Compose，Web `http://localhost:3000`，API
  `http://localhost:8000`
- 浏览器：Google Chrome
- 入口：`/data/assets`
- 桌面视口：1490 × 768
- 窄屏视口：Chrome Device Toolbar，390 × 844
- 账号：本地 development 演示账号

## 验收方法

真实 development API 用于验证登录态、空目录、错误与恢复。由于 G5 不允许把
验收样本写入业务数据库，也不能实际执行 production 发布，Snapshot 成功态和危险
确认使用 Chrome DevTools 在当前页面临时替换 `fetch` 响应；夹具只存在于该页面
内存，刷新即消失，不读取或修改 cookie、token、数据库和对象存储。

## Chrome 验收结果

| 场景 | 操作与观察 | 结果 |
| --- | --- | --- |
| 桌面布局 | 打开 `/data/assets`，检查工作区标题、隔离标识、七个入口、筛选表单和空态 | 通过；主侧栏、上下文栏与工作区层级清晰，无重叠 |
| 窄屏布局 | 以 390 × 844 打开资产页 | 通过；主侧栏隐藏，工作区导航可横向滚动，表单单列排列，正文无页面级横向溢出 |
| 键盘与焦点 | 从“名称或资产 key”连续按 `Tab` | 通过；焦点依次进入“资产类型”和“应用筛选”，控件均有可访问名称 |
| 成功与空态 | 真实 API 返回空资产、Source、AutomationPolicy 和 Run；临时夹具返回一个日 K Snapshot 与一个 production Release | 通过；空态提供恢复动作；成功态分别显示 Snapshot 完整性和 Release channel/generation |
| 加载态 | 使用 Chrome 3G 节流访问未缓存的 Run 页面，并结合定向组件测试检查 LoadingState | 通过；加载期间保留页面框架，不显示伪造业务状态 |
| 错误态 | 短暂停止本地 API，进入 `/data/automations` | 通过；页面显示“数据加载失败”、稳定错误内容和“重新加载”动作 |
| 恢复态 | 恢复 API 健康后点击“重新加载” | 通过；错误消失并进入“尚无自动化政策”空态，不需要整页刷新 |
| 表单标签 | 检查资产筛选、AutomationPolicy 表单、Snapshot Fitness 与查询预览 | 通过；输入、选择、日期和 JSON 字段均有 label 或等价可访问名称 |
| 下游影响 | 打开固定日 K Snapshot 详情 | 通过；展示 coverage、quality、manifest hash、Release 历史和 lineage consumer，未暴露对象 URI |
| 危险确认 | 选择 `production`，填写原因并评估 Fitness | 通过；未得到 `allowed` 或未勾选独立确认时按钮禁用；两项满足后才启用红色“确认发布到 production”按钮 |
| 非破坏性 | 危险按钮启用后停止操作 | 通过；未调用发布 API，未产生 Release、审计或数据库变更 |

## 自动化验证

- G5 定向 Vitest：8 个文件，26 项用例通过。
- Web 完整 Vitest：62 个文件，404 项用例通过。
- ESLint：通过，零 warning。
- TypeScript：通过。
- Next.js production build：通过，所有 `/data/*` 新旧隔离路由均成功生成。
- G5 静态门禁：正式新工作台路由完整；新组件不存在旧
  `features/data`、旧 data client、旧 data type 或 `products/items` API 依赖。
- 目标数据平台 API 定向回归：Catalog、Operations、Quality/Release、Access 共
  20 项用例通过。
- API Ruff 与 strict mypy：通过，395 个源文件无类型错误。
- OpenAPI manifest 与生成 TypeScript：和当前应用一致。

## 结论

`DM-36` 验收通过。新数据工作台已在隔离入口覆盖资产、来源、自动化、运行、质量、
Snapshot/Release 与查询接入；旧生产工作台暂时隔离在 `/data/products` 与
`/data/legacy/*`，新工作台没有旧 client/type/import 或兼容 facade。G8 切换前
不得把新入口替换为生产主导航，G8 必须直接删除旧页面。
