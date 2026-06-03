# 数据源管理指挥中心档案化重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“数据源管理”前端重构为“顶部行动摘要 + 左侧数据源目录 + 右侧数据源档案”的治理控制台。

**Architecture:** 不改变 API 契约和 `DataCenter` 的数据加载/保存/测试状态流，只重构 `DataSourcePanel`、`DataSourceSummary` 和 `DataSourceWorkbench` 的信息架构。测试先锁定新文案、布局角色和关键交互，再实现局部 helper 与组件结构调整，保持页面层使用 shadcn-ui 和项目现有 UI 组件。

**Tech Stack:** Next.js、React、TypeScript、Vitest、Testing Library、shadcn-ui、lucide-react、Tailwind semantic tokens。

---

## File Structure

- Modify: `apps/web/src/features/data/data-center.test.tsx`
  - 负责锁定数据源管理新信息架构、默认选中、切换、保存、测试和批量检查行为。
- Modify: `apps/web/src/features/data/data-source-summary.tsx`
  - 负责顶部行动摘要指标、批量检查按钮和 summary helper。
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
  - 负责两栏控制台布局、数据源目录分组、数据源条目选中态和 active provider 传递。
- Modify: `apps/web/src/features/data/data-source-workbench.tsx`
  - 负责右侧数据源档案、接入建议、配置、探活证据和原始接口展示。
- Existing helper: `apps/web/src/features/data/data-source-provider-status.tsx`
  - 复用 `nextProviderActionText`、`providerTypeText`、`authTypeText`、`providerHealthText` 等状态文案。

### Task 1: 用测试锁定新控制台信息架构

**Files:**
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Write the failing test assertions**

在现有 `it("数据源管理页面以工作台方式展示摘要、列表和当前数据源详情", async () => { ... })` 中替换旧结构断言，加入以下断言：

```tsx
expect(screen.getByRole("heading", { name: "数据源管理" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "数据源指挥中心" })).toBeTruthy();
expect(screen.getByText("先判断整体健康，再选择数据源处理配置、探活和接口证据。")).toBeTruthy();
expect(screen.getByText("接入覆盖")).toBeTruthy();
expect(screen.getByText("当前可用")).toBeTruthy();
expect(screen.getByText("待处置")).toBeTruthy();
expect(screen.getByText("最近探活")).toBeTruthy();
expect(screen.getByRole("heading", { name: "数据源目录" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "AKShare 数据源档案" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "接入建议" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "连接配置" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "探活证据" })).toBeTruthy();
expect(screen.getByText("无需填写 Token 或 SDK 包名，系统使用内置 AKShare 运行时。")).toBeTruthy();
```

- [ ] **Step 2: Add TuShare dossier assertions**

在同一个测试中切换到 TuShare Pro，并断言右侧档案切换和配置项收敛：

```tsx
fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
expect(screen.getByRole("heading", { name: "TuShare Pro 数据源档案" })).toBeTruthy();
expect(screen.getByText("先保存配置，再测试连接。")).toBeTruthy();
expect(screen.getByLabelText("TuShare Pro Token")).toBeTruthy();
expect(screen.queryByLabelText("TuShare Pro Python SDK 包名")).toBeNull();
expect(screen.queryByLabelText("TuShare Pro 请求超时秒数")).toBeNull();
```

- [ ] **Step 3: Run targeted test and verify RED**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据源管理页面以工作台方式展示摘要、列表和当前数据源详情"
```

Expected: FAIL，因为当前页面仍展示“运行摘要”和“当前数据源操作台”，尚未展示“数据源指挥中心”和新的档案层级说明。

### Task 2: 重构顶部行动摘要

**Files:**
- Modify: `apps/web/src/features/data/data-source-summary.tsx`
- Test: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Rename summary shell and metrics**

将 `DataSourceSummary` 的标题与说明改为：

```tsx
<h4 className="text-sm font-semibold text-foreground" id="data-source-summary-heading">
  数据源指挥中心
</h4>
<p className="text-xs leading-5 text-muted-foreground">
  先判断整体健康，再选择数据源处理配置、探活和接口证据。
</p>
```

将 `buildSummaryItems` 返回的四个 label 保持为：

```ts
return [
  { icon: PlugZap, label: "接入覆盖", value: `${registeredCount}/${providerItems.length}`, tone: providerItems.length === 0 ? "neutral" : registeredCount === providerItems.length ? "ok" : "degraded" },
  { icon: CheckCircle2, label: "当前可用", value: `${availableCount}/${providerItems.length}`, tone: providerItems.length === 0 ? "neutral" : availableCount > 0 ? "ok" : "degraded" },
  { icon: Activity, label: "待处置", value: `${treatmentCount}`, tone: treatmentCount > 0 ? "degraded" : "ok" },
  { icon: Clock3, label: "最近探活", value: formatDateTime(latestCheckedAt ?? null), tone: "neutral" },
];
```

- [ ] **Step 2: Keep batch action behavior unchanged**

确认按钮仍使用以下结构，避免破坏已有批量检查测试：

```tsx
<Button
  className="self-start sm:self-auto"
  disabled={isTestingAllProviders}
  onClick={onTestAllProviders}
  size="sm"
  type="button"
  variant="outline"
>
  <PlayCircle data-icon="inline-start" />
  {isTestingAllProviders ? "检查中..." : "检查全部"}
</Button>
```

- [ ] **Step 3: Run targeted test and verify summary is GREEN after later tasks**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据源管理页面以工作台方式展示摘要、列表和当前数据源详情"
```

Expected after implementation: PASS for summary-related assertions; if档案断言仍失败，继续 Task 3。

### Task 3: 重构目录与档案布局

**Files:**
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Modify: `apps/web/src/features/data/data-source-workbench.tsx`
- Test: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Change DataSourcePanel body to command layout**

将 `DataSourcePanel` 中目录与详情容器改为两栏控制台结构：

```tsx
<section className="flex flex-col gap-4" aria-label="数据源控制台">
  <div className="grid gap-4 xl:grid-cols-[minmax(260px,0.38fr)_minmax(0,1fr)]">
    <section
      className="flex min-w-0 flex-col gap-4 rounded-md border border-border bg-background p-4"
      aria-labelledby="data-source-directory-heading"
    >
      {/* directory header and provider groups */}
    </section>

    {activeProvider ? (
      <ProviderOperationsPanel ... />
    ) : (
      <EmptyState title="暂无可管理数据源">当前目录中没有可管理的数据源。</EmptyState>
    )}
  </div>
</section>
```

- [ ] **Step 2: Improve ProviderListButton scanability**

保留 `Button`，将标签区调整为来源类型、认证方式、数据项数量：

```tsx
<span className="flex flex-wrap gap-1.5">
  <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
  <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
  <Badge variant="secondary">{provider.supported_datasets.length} 项</Badge>
</span>
```

如果当前文件还未导入 `authTypeText`，从 `./data-source-provider-status` 补充导入。

- [ ] **Step 3: Rename workbench heading**

在 `DataSourceWorkbench` 顶部将区域标题从“当前数据源操作台”改为：

```tsx
<h4 className="text-sm font-semibold text-foreground" id="current-data-source-workbench-heading">
  数据源档案
</h4>
<p className="mt-1 text-xs leading-5 text-muted-foreground">
  围绕当前数据源维护配置、验证连接并查看接口证据。
</p>
```

保留 `aria-labelledby="current-data-source-workbench-heading"`，避免破坏语义结构。

- [ ] **Step 4: Add explicit access recommendation heading**

将现有 `Alert` 包进有标题的 section：

```tsx
<section className="flex flex-col gap-3" aria-labelledby="provider-recommendation-heading">
  <DataSourceSectionTitle icon={ShieldCheck} title="接入建议" id="provider-recommendation-heading" />
  <Alert className="border-primary/20 bg-primary/5">
    <ShieldCheck className="text-primary" />
    <AlertDescription className="text-foreground">
      {nextProviderActionText(provider, providerRecord)}
    </AlertDescription>
  </Alert>
</section>
```

如果 `DataSourceSectionTitle` 当前没有 `id` 参数，按 Task 4 扩展它。

- [ ] **Step 5: Run targeted test and verify GREEN**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据源管理页面以工作台方式展示摘要、列表和当前数据源详情"
```

Expected: PASS。

### Task 4: 完善区块标题语义与回归测试

**Files:**
- Modify: `apps/web/src/features/data/data-source-section.tsx`
- Modify: `apps/web/src/features/data/data-source-workbench.tsx`
- Test: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Add optional id to DataSourceSectionTitle**

将组件签名改为：

```tsx
export function DataSourceSectionTitle({
  icon: Icon,
  id,
  title,
}: {
  icon: LucideIcon;
  id?: string;
  title: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <Icon className="size-4 text-muted-foreground" />
      <h5 className="text-sm font-semibold text-foreground" id={id}>
        {title}
      </h5>
    </div>
  );
}
```

- [ ] **Step 2: Ensure section headings are queryable**

在 `DataSourceWorkbench` 中为主要区块使用标题：

```tsx
<WorkbenchSection action={<Badge variant="secondary">{provider.supported_datasets.length} 个数据项</Badge>} icon={Database} title="支持的数据项">
  ...
</WorkbenchSection>

<WorkbenchSection action={...} icon={KeyRound} title="连接配置">
  ...
</WorkbenchSection>

<WorkbenchSection icon={Activity} title="探活证据">
  <ProviderHealthEvidence providerRecord={providerRecord} />
</WorkbenchSection>
```

确认测试可用：

```tsx
expect(screen.getByRole("heading", { name: "连接配置" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "探活证据" })).toBeTruthy();
```

- [ ] **Step 3: Run focused data-source tests**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据源"
```

Expected: PASS。

### Task 5: 全量前端验证与视觉核验

**Files:**
- Verify only unless failures require scoped fixes.

- [ ] **Step 1: Run quality checks**

Run:

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

Expected: all commands exit 0.

- [ ] **Step 2: Start dev server for visual inspection**

Run:

```bash
npm run dev --workspace web
```

Expected: Next.js dev server starts and prints a local URL.

- [ ] **Step 3: Use Chrome plugin for browser inspection**

Open the data source page in Chrome:

```text
http://localhost:3000/data/sources
```

Verify:

- Desktop first viewport shows summary, directory and dossier without overlap.
- Mobile width stacks as summary → directory → dossier.
- “检查全部”“测试连接”“保存配置” buttons are visible and not clipped.
- AKShare and TuShare Pro switching updates the dossier title and configuration area.

If Chrome plugin is unavailable, state the limitation and do not claim screenshot-based verification.

## Self-Review

- Spec coverage: Tasks cover顶部行动摘要、左侧目录、右侧档案、接入建议、连接配置、探活证据、移动顺序和验证命令。
- Placeholder scan: no unresolved implementation placeholders.
- Type consistency: snippets use existing `DataProviderCatalogItemRead`、`DataProviderWithHealthRead`、`StatusTone`、`LucideIcon`、`DataSourceSectionTitle` and existing callback names.
