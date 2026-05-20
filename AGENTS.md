# 项目协作指令

## 语言规范

- 面向开发者和用户的内容默认使用中文，包括 commit message、PR 描述、代码注释、文档、日志消息、错误提示、界面文案、测试描述、脚本输出说明等。
- 必要的技术标识保持英文，包括 key、变量名、函数名、类名、文件名、目录名、枚举值、状态值、API 字段、环境变量、命令参数、数据库字段等。
- 遵循主流项目风格：代码结构、命名方式和格式化规则优先与仓库现有约定保持一致，不为中文化而破坏生态工具、框架或协议的常规写法。
- 新增用户可见文案时，应使用自然、清晰、专业的中文；避免中英文混杂，除非英文是产品、协议、库、命令或字段的正式名称。
- 新增注释时，仅在解释复杂业务逻辑、边界条件或设计取舍时使用中文注释，避免重复描述代码本身。

## 提交与协作

- commit message 使用中文描述变更意图，可保留英文 scope、ticket、模块名或约定式提交类型，例如 `feat(api): 增加持仓同步任务`。
- issue、PR、review 回复和变更说明默认使用中文；引用外部英文接口、错误码或日志时保留原文并补充中文说明。
- 如果用户在后续会话中没有另行说明，继续执行以上语言规范。

## 前端组件规范

- 前端新增或重构 UI 时，必须优先遵循 `docs/frontend_ui_guidelines.md`，默认使用 shadcn-ui 组件体系和 `apps/web/src/components/ui` 中已安装的组件。
- 新增通用 UI 能力时，优先通过 `npx shadcn@latest add <component>` 引入官方组件源码，再按项目主题 token 和现有组合方式做少量适配。
- 页面层应优先组合 `Button`、`Card`、`Input`、`Field`、`FieldLabel`、`Alert`、`Badge`、`Select`、`Table`、`Textarea`、`Separator` 等基础组件；避免为常见按钮、表单、提示、状态标签和表格重复手写样式。
- 业务页面不要直接书写原生 `<button>`、`<input>`、`<select>`、`<textarea>`、`<table>`、`<label>`；这些只应存在于 `apps/web/src/components/ui` 的基础组件内部。
- Tailwind 样式优先使用语义 token，例如 `bg-background`、`text-muted-foreground`、`border-border`、`bg-primary`；避免直接使用临时色值破坏主题一致性。

## 前端图形化测试

- 需要进行前端图形化测试、浏览器交互检查、截图核验或视觉回归排查时，统一使用 Use Computer 或 Chrome 插件，并通过 Chrome 完成测试。
- 不要随机采用其他浏览器自动化或图形化测试方式；如 Use Computer 和 Chrome 插件不可用，应先说明限制并征得用户确认后再选择替代方案。
