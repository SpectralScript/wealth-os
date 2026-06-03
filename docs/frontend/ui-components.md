# UI 组件规范

本文档是 WealthQuant 前端 UI 的长期开发约束。任何新增页面、重构页面、修复交互或新增通用组件时，都必须优先遵循本文档，避免脱离 shadcn-ui 组件体系。

适用范围：V0 基础页面和 V1 工作流页面通用。

## 核心原则

- 前端 UI 默认使用 shadcn-ui 组件体系，项目落点为 `apps/web/src/components/ui`。
- 页面层优先组合已有 shadcn-ui 组件；只有在 shadcn-ui 或现有 `components/ui` 无法表达业务语义时，才允许补充轻量布局 markup。
- 通用 UI 能力不在业务页面中临时手写；应先检查 `apps/web/src/components/ui`，必要时通过 `npx shadcn@latest add <component>` 引入官方组件源码。
- 业务页面可以保留 `section`、`form`、`div`、`p`、`dl` 等语义和布局结构，但控件、反馈、弹层、表格、状态、卡片和表单组合应尽量来自 shadcn-ui。

## 组件选择

新增或重构 UI 时，按以下优先级选择：

- 动作：`Button`
- 容器和信息块：`Card`、`CardHeader`、`CardTitle`、`CardDescription`、`CardContent`、`CardFooter`
- 表单：`FieldGroup`、`Field`、`FieldLabel`、`Input`、`Textarea`、`Select`、`Checkbox`、`DatePicker`、`MonthPicker`
- 反馈：`Alert`、`EmptyState`、`LoadingState`、`Skeleton`、`sonner` toast
- 状态：`Badge`、`StatusPill`
- 数据展示：`Table`、`TableHeader`、`TableBody`、`TableRow`、`TableHead`、`TableCell`
- 弹层：`Dialog`、`Popover`
- 分隔：`Separator`

## 禁止和限制

- 不要在业务页面直接写原生 `<button>`、`<input>`、`<select>`、`<textarea>`、`<table>`、`<thead>`、`<tbody>`、`<label>`；这些只应存在于 `components/ui` 的基础组件内部。
- 不要为常见 UI 手写 `rounded-md border ...` 卡片式容器；优先使用 `Card/CardContent`。
- 不要为暂无数据、加载中、通知、错误提示重复手写样式；优先使用 `EmptyState`、`LoadingState`、`Alert`、`sonner`。
- 不要在业务页面直接使用旧式 `Label`；表单标签使用 `FieldLabel`，并与控件 `id` 通过 `htmlFor` 关联。
- 不要使用 `space-x-*`、`space-y-*`；使用 `flex`/`grid` 搭配 `gap-*`。
- 宽高相等时使用 `size-*`，避免 `h-* w-*` 重复写法。
- Tailwind 颜色优先使用语义 token，如 `bg-background`、`bg-card`、`bg-muted`、`text-muted-foreground`、`border-border`、`bg-primary`。

## 表单规范

- 表单内容必须使用 `FieldGroup` 组织，单项使用 `Field`。
- `FieldLabel` 必须设置 `htmlFor`，对应控件必须设置稳定 `id`。
- `SelectItem` 必须放在 `SelectGroup` 内。
- 日期和月份选择使用项目的 `DatePicker`、`MonthPicker`，不要回退到原生日期输入。
- 校验和禁用态优先沿用 shadcn-ui 的属性模式，例如 `disabled`、`aria-invalid`、`data-invalid`。

## 新增组件流程

1. 先搜索 `apps/web/src/components/ui` 是否已有组件。
2. 已有组件可满足时，页面层只做组合，不新增手写基础控件。
3. 缺少通用组件时，优先运行：

   ```bash
   npx shadcn@latest add <component>
   ```

4. 引入后检查生成文件是否符合项目别名、主题 token、中文文案和现有组合方式。
5. 业务特定组合可以沉淀为 `features/*/*-workspace-frame.tsx` 或局部组件，但底层仍应组合 `components/ui`。

## 提交前检查

涉及前端 UI 的变更，至少运行：

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
```

如果变更影响路由、布局、服务端组件或构建输出，还应运行：

```bash
npm run build --workspace web
```

如果变更需要图形化测试、浏览器交互检查、截图核验或视觉回归排查，统一使用 Use Computer 或 Chrome 插件，并通过 Chrome 完成测试；不要随机采用其他浏览器自动化或图形化测试方式。

建议额外扫描常见脱离 shadcn-ui 的遗留模式：

```bash
rg -n "<FieldLabel(?![^>]*htmlFor)|<Label|from \"@/components/ui/label\"|<button|<input|<select|<textarea|<table|<thead|<tbody|<label" apps/web/src --pcre2 --glob '!**/*.test.tsx' --glob '!**/components/ui/**'
rg -n "space-y-|space-x-|animate-pulse|<hr" apps/web/src --glob '!**/*.test.tsx'
```

这些扫描不代表所有 UI 问题，但能及时发现最常见的偏离。
