# 数据源管理前端二次优化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“数据源管理”优化为“数据治理视角 + 运维驾驶舱摘要”的实用工作台。

**Architecture:** 继续在 `DataSourcePanel` 内完成局部重构，不新增路由、不改变 API 契约。通过小型局部 helper 计算治理状态、处理项、接入建议和数据源档案展示文本，保持业务页面组合 shadcn-ui 基础组件。

**Tech Stack:** Next.js、React、TypeScript、Vitest、Testing Library、shadcn-ui、lucide-react、Tailwind semantic tokens。

---

### Task 1: 测试锁定治理工作台信息架构

**Files:**
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Write the failing test**

更新现有 `"数据源管理页面以工作台方式展示摘要、列表和当前数据源详情"` 测试，要求新文案存在：

```tsx
expect(screen.getByText("治理状态")).toBeTruthy();
expect(screen.getByText("可用数据源")).toBeTruthy();
expect(screen.getByText("需处理项")).toBeTruthy();
expect(screen.getByRole("heading", { name: "AKShare 数据源档案" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "接入建议" })).toBeTruthy();
expect(screen.getByText("适合作为公开补充源、校验源和轻量研究源。")).toBeTruthy();
expect(screen.getByRole("heading", { name: "连接配置" })).toBeTruthy();
expect(screen.getByRole("heading", { name: "探活证据" })).toBeTruthy();
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx`

Expected: FAIL，因为当前页面仍展示“已注册”“AKShare 操作面板”“健康状态明细”等旧工作台文案。

- [ ] **Step 3: Update tests for TuShare Pro档案**

在同一测试中切换 TuShare Pro 后断言：

```tsx
fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
expect(screen.getByRole("heading", { name: "TuShare Pro 数据源档案" })).toBeTruthy();
expect(screen.getByText("适合作为主数据源，优先用于稳定同步和覆盖优先的数据项目。")).toBeTruthy();
expect(screen.getByLabelText("TuShare Pro Token")).toBeTruthy();
expect(screen.queryByLabelText("TuShare Pro Python SDK 包名")).toBeNull();
```

- [ ] **Step 4: Run test to verify it still fails for production UI**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx`

Expected: FAIL，失败点仍来自未实现的新标题/建议文案。

### Task 2: 实现治理摘要与数据源档案面板

**Files:**
- Modify: `apps/web/src/features/data/data-source-panel.tsx`

- [ ] **Step 1: Rename summary labels and compute treatment count**

将 summary labels 从“已注册/可用/需配置/最近探活”调整为：

```ts
return [
  { icon: ShieldCheck, label: "治理状态", value: governanceStatusText(providerItems, providers), tone: governanceStatusTone(providerItems, providers) },
  { icon: CheckCircle2, label: "可用数据源", value: `${availableCount}/${providerItems.length}`, tone: availableCount > 0 ? "ok" : "degraded" },
  { icon: Activity, label: "需处理项", value: `${treatmentCount}`, tone: treatmentCount > 0 ? "degraded" : "ok" },
  { icon: Database, label: "最近探活", value: formatDateTime(latestCheckedAt ?? null), tone: "neutral" },
];
```

新增 helper：

```ts
function providerNeedsTreatment(provider: DataProviderCatalogItemRead, providers: DataProviderWithHealthRead[]) {
  const record = providers.find((item) => item.code === provider.code);
  return !record || !record.is_active || record.health?.status !== "OK";
}
```

- [ ] **Step 2: Rename operations panel title and sections**

将右侧标题改为：

```tsx
<h4 className="text-lg font-semibold text-foreground">{provider.name} 数据源档案</h4>
```

将“健康状态明细”改为“探活证据”。

- [ ] **Step 3: Add access recommendation section**

在连接配置前增加：

```tsx
<section className="flex flex-col gap-3" aria-label="接入建议">
  <SectionTitle icon={ShieldCheck} title="接入建议" />
  <div className="rounded-md border border-border bg-muted/20 p-3 text-sm leading-6 text-muted-foreground">
    {providerRecommendationText(provider)}
  </div>
</section>
```

新增 helper：

```ts
function providerRecommendationText(provider: DataProviderCatalogItemRead) {
  if (provider.code === "akshare") {
    return "适合作为公开补充源、校验源和轻量研究源。无需授权，适合快速探活与补全。";
  }
  if (provider.code === "tushare") {
    return "适合作为主数据源，优先用于稳定同步和覆盖优先的数据项目。需要维护 Token 配置。";
  }
  return "请根据认证方式、覆盖数据项目和探活结果决定接入优先级。";
}
```

- [ ] **Step 4: Extract repeated section title**

新增局部组件：

```tsx
function SectionTitle({ icon: Icon, title }: { icon: typeof Database; title: string }) {
  return (
    <div className="flex items-center gap-2">
      <Icon className="size-4 text-muted-foreground" />
      <h5 className="text-sm font-semibold text-foreground">{title}</h5>
    </div>
  );
}
```

替换连接配置、支持的数据项目、探活证据中的重复标题 markup。

- [ ] **Step 5: Run targeted tests**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx`

Expected: PASS。

### Task 3: 视觉打磨与全量验证

**Files:**
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Tighten provider list anatomy**

左侧列表保留 `Button`，增强可扫读信息：

```tsx
<Badge variant="secondary">{provider.supported_datasets.length} 个数据项目</Badge>
```

保留认证方式和来源类型，不添加市场/地域字段。

- [ ] **Step 2: Ensure table labels match spec**

探活证据表格保持字段：

```tsx
注册状态、启用状态、健康状态、检查时间、最近成功、最近失败、延迟、探活 API、探活标的
```

- [ ] **Step 3: Run front-end quality checks**

Run:

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

Expected: all commands exit 0.

- [ ] **Step 4: Browser verification**

Start preview with polling if needed:

```bash
WATCHPACK_POLLING=true npm run dev --workspace web -- -p 3002
```

Open Chrome:

```bash
open -a "Google Chrome" "http://localhost:3002/data?workspace=sources"
```

Use Computer/Chrome plugin to inspect rendered layout if available. If the tool times out, record the limitation and rely on test/build verification without claiming screenshot QA.

## Self-Review

- Spec coverage: summary, grouping, AKShare/TuShare differences, connection config, dataset chips, probe evidence, tests and visual verification are covered.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: helpers use existing `DataProviderCatalogItemRead`, `DataProviderWithHealthRead`, `StatusTone`, and lucide icon types already present in `data-source-panel.tsx`.
