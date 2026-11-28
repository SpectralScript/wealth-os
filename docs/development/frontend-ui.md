# 前端 UI 开发规范

类型：开发规范
状态：维护中
最后核验：2026-11-26
权威范围：界面文案、前端组件选择、目录边界、表单、样式、可访问性和验证

本文档是 WealthOS 前端 UI 的唯一权威规范。`AGENTS.md` 直接引用本文件，不再维护额外的兼容入口或重复摘要。

## 必须遵守的核心原则

- 前端 UI 默认使用 shadcn/ui 官方原始组件，项目落点为 `apps/web/src/components/ui`；官方组件是基础控件的默认实现，不以自研同类组件作为起点。
- 页面层必须优先组合已有 shadcn/ui 组件；只有在 shadcn/ui 或现有 `components/ui` 无法表达业务语义时，才允许补充轻量布局 markup。
- 通用 UI 能力不在业务页面中临时手写；应先检查 `apps/web/src/components/ui`，必要时通过 `npx shadcn@latest add <component>` 引入官方组件源码。
- 允许根据实际使用场景优化已引入的源码，但必须保留官方组件的基础结构、交互语义、可访问性约束和通用 API；优先使用官方 variants、组合模式与项目语义 token，不做无业务依据的重写。
- 通用的基础能力优化必须沉淀在 `components/ui`；跨页面布局放在 `components/layout`，业务特定组合放在对应 `features`，不得将具体业务状态或流程逻辑耦合进基础组件。
- 偏离官方组件实现前，必须确认现有组件和官方 registry 均无法满足需求，并在代码注释或变更说明中记录业务原因、影响范围和验证结果。
- 业务页面可以保留 `section`、`form`、`div`、`p`、`dl` 等语义和布局结构，但控件、反馈、弹层、表格、状态、卡片和表单组合必须优先来自 shadcn/ui。

## 投资工作流体验

- 页面优先回答“现在先看什么、下一步做什么、从哪里恢复”，避免只堆叠数据卡片。
- 总览页中的待办、风险、数据、研究、交易和复盘模块必须提供明确跳转入口。
- 可恢复的空态使用 `EmptyState` 的 action 或 `EmptyActionGroup`，并给出数据检查、信号复查、交易前风控或复盘等真实动作。
- 空队列只表示当前没有队列项，不表示用户没有日常巡检任务。

## 界面文案

- 所有页面及共享界面优先用分组、标题层级、控件位置、选中状态和反馈表达结构与操作。保留能帮助用户理解用途、数据口径或下一步的说明，省略装饰性徽标、重复标题和复述控件的文字。
- 页面标题清楚时直接进入内容。复杂工作区可在标题下用一句话说明用途、适用范围或与相邻页面的关系。宽屏将主要操作放在标题区右侧，窄屏允许换行。
- 在相关字段、指标或按钮旁显示输入示例、单位、限制、权限及操作后果。字段说明使用 `FieldDescription`，通过 `aria-describedby` 关联。用户填写时仍需参考的信息应持续可见，展开帮助用于补充细节。
- 空态、加载态和错误态应反映实际情况。首次使用、缺少前置条件或无法继续时，简短说明原因或完成下一步的价值，并为可恢复情形提供直接入口。状态徽标与计数用于辅助判断和筛选。
- 评审时分别检查首次访问和日常使用，确认用户有足够的信息定位页面、完成操作和理解结果，同时能快速找到主要内容。

参考 [GOV.UK Design System 的输入字段指南](https://design-system.service.gov.uk/components/text-input/#avoid-placeholder-text)和 [Carbon Design System 的空态指南](https://www.carbondesignsystem.com/building-blocks/core/patterns/empty-states)。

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

## 页面节奏与响应式布局

- 完整页面使用 `PageStack` 与 `PageHeader`，每页一个一级标题。页头可放必要的状态或口径，以及页面级主要操作。区块标题由 `CardTitle` 或 `WorkspaceSection` 表达。
- `CardContent` 默认带四周内边距，也适用于只有内容的筛选卡片。图表或横向滚动表格确需贴边时显式使用 `p-0`。当一个区块有多个子区时，用容器 `gap` 设置间距。
- 宽表在表格容器内滚动。目录与详情在桌面可并排，窄屏需要可见的返回入口，并把键盘焦点交给切换后的内容。弹窗过高时在弹窗内滚动，保留关闭和确认操作。
- 数值使用等宽数字排版，补充说明使用统一的次要文字颜色。主题颜色从语义 token 读取。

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

## UI 专项检查

通用 lint、typecheck、Vitest、build 和 Chrome 验证统一按[测试指南](testing.md)执行。本规范只补充 UI 结构扫描：

```bash
rg -n "<FieldLabel(?![^>]*htmlFor)|<Label|from \"@/components/ui/label\"|<button|<input|<select|<textarea|<table|<thead|<tbody|<label" apps/web/src --pcre2 --glob '!**/*.test.tsx' --glob '!**/components/ui/**'
rg -n "space-y-|space-x-|animate-pulse|<hr" apps/web/src --glob '!**/*.test.tsx'
```

扫描结果需要人工判断；它们用于发现最常见的偏离，不替代组件测试、可访问性检查或真实浏览器验证。
