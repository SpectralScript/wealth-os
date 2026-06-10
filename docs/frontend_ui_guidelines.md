# 前端 UI 开发指南

本文件是项目协作指令中引用的稳定入口。完整组件规范维护在
[`docs/frontend/ui-components.md`](frontend/ui-components.md)，新增或重构前端 UI 时应同时遵循该文档和下面的项目级约束。

## 优先使用的公共组件

- 页面与工作台框架：`PageIntroCard`、`WorkspacePanel`、`WorkspaceSection`、`WorkflowTabs`
- 操作队列：`ActionList`
- 证据与事实列表：`EvidenceList`
- 空态、加载态和恢复路径：`EmptyState`、`EmptyActionGroup`、`LoadingState`
- 基础 shadcn-ui：`Button`、`Card`、`Input`、`Field`、`FieldLabel`、`Alert`、`Badge`、`Select`、`Table`、`Textarea`、`Separator`

## 投资工作流约束

- 面向个人中低频量化证券投资者，页面优先回答“现在先看什么、下一步做什么、从哪里恢复”。
- 总览页的待办、风险、数据、研究、交易和复盘模块应提供明确跳转入口，不留下只能阅读的死空态。
- `EmptyState` 若代表用户可恢复的缺口，应配置 `actionItems` 或 `EmptyActionGroup`，并使用有业务含义的 `actionsLabel`/`label`，例如“交易待办巡检路径”。
- 空队列不等于无事可做；对低频投资流程，应给出数据检查、信号复查、交易前风控、复盘记录等日常巡检入口。

## 样式和组件边界

- 业务页面不要直接写原生 `<button>`、`<input>`、`<select>`、`<textarea>`、`<table>`、`<label>`。
- Tailwind 颜色优先使用语义 token，如 `bg-background`、`bg-card`、`bg-muted`、`text-muted-foreground`、`border-border`、`bg-primary`。
- 不为常见卡片、按钮、表单、提示、状态标签、表格和空态重复手写样式；先组合 `apps/web/src/components/ui` 与 `apps/web/src/components/layout` 中的现有组件。

## 提交前验证

涉及前端 UI 的变更至少运行：

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
```

影响路由、布局或构建输出时，再运行：

```bash
npm run build --workspace web
```

需要图形化测试、浏览器交互检查、截图核验或视觉回归排查时，按项目约定通过 Chrome/Use Computer 完成。
