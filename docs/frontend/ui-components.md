# UI 组件规范

本文档是 WealthQuant 前端 UI 的长期开发约束。任何新增页面、重构页面、修复交互或新增通用组件时，都必须优先遵循本文档，避免脱离 shadcn/ui 组件体系。

适用范围：V0 基础页面和 V1 工作流页面通用。

## 必须遵守的核心原则

- 前端 UI 默认使用 shadcn/ui 官方原始组件，项目落点为 `apps/web/src/components/ui`；官方组件是基础控件的默认实现，不以自研同类组件作为起点。
- 页面层必须优先组合已有 shadcn/ui 组件；只有在 shadcn/ui 或现有 `components/ui` 无法表达业务语义时，才允许补充轻量布局 markup。
- 通用 UI 能力不在业务页面中临时手写；应先检查 `apps/web/src/components/ui`，必要时通过 `npx shadcn@latest add <component>` 引入官方组件源码。
- 允许根据实际使用场景优化已引入的源码，但必须保留官方组件的基础结构、交互语义、可访问性约束和通用 API；优先使用官方 variants、组合模式与项目语义 token，不做无业务依据的重写。
- 通用的基础能力优化必须沉淀在 `components/ui`；跨页面布局放在 `components/layout`，业务特定组合放在对应 `features`，不得将具体业务状态或流程逻辑耦合进基础组件。
- 偏离官方组件实现前，必须确认现有组件和官方 registry 均无法满足需求，并在代码注释或变更说明中记录业务原因、影响范围和验证结果。
- 业务页面可以保留 `section`、`form`、`div`、`p`、`dl` 等语义和布局结构，但控件、反馈、弹层、表格、状态、卡片和表单组合必须优先来自 shadcn/ui。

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
3. 缺少通用组件时，必须运行官方 CLI 引入源码：

   ```bash
   npx shadcn@latest add <component>
   ```

4. 引入后检查生成文件是否符合项目别名、主题 token、中文文案、可访问性和现有组合方式。
5. 优化官方组件时先使用 `npx shadcn@latest add <component> --dry-run` 和 `--diff <file>` 对比上游；保留现有有效适配，未经明确确认不得使用 `--overwrite` 覆盖本地修改。
6. 业务特定组合可以沉淀为 `features/*/*-workspace-frame.tsx` 或局部组件，但底层仍应组合 `components/ui`。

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
