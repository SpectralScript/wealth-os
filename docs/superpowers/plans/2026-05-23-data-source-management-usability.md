# 数据源管理可用性优化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“数据源管理”从状态展示升级为可完成配置、探活、数据项目来源路由和问题处置判断的可用工作台。

**Architecture:** 继续复用现有 DataHub API，不新增后端契约；前端在 `DataCenter` 消费 `fetchDataSourceSelections` 返回值，并把来源策略、保存状态和配置校验下沉到 `DataSourcePanel`。页面仍使用 shadcn-ui 基础组件，保留当前工作区已有改动并做增量增强。

**Tech Stack:** Next.js、React、TypeScript、Testing Library、Vitest、shadcn-ui、Tailwind semantic tokens、现有 DataHub REST API。

---

### Task 1: 让来源策略进入数据源管理页

**Files:**
- Modify: `apps/web/src/features/data/data-center.tsx`
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Write the failing test**

在“数据源管理页面以工作台方式展示摘要、列表和当前数据源详情”用例中增加断言：

```tsx
expect(screen.getByRole("heading", { name: "数据项目来源策略" })).toBeTruthy();
expect(screen.getByText("A 股日 K 数据")).toBeTruthy();
expect(screen.getByRole("combobox", { name: "A 股日 K 数据主数据源" })).toBeTruthy();
expect(screen.getByText("当前主源：TuShare Pro")).toBeTruthy();
expect(screen.getByText("备用源：AKShare")).toBeTruthy();
```

- [ ] **Step 2: Verify RED**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据源管理页面以工作台方式展示摘要、列表和当前数据源详情"`

Expected: FAIL，当前 `DataSourcePanel` 没有来源策略区，且 `fetchDataSourceSelections` 返回值未进入页面状态。

- [ ] **Step 3: Add source selection state**

在 `DataCenter` 中新增：

```ts
const [sourceSelections, setSourceSelections] = useState<DataSourceSelectionRead[]>([]);
```

修改快照返回：

```ts
const [overview, providers, jobs, qualityIssues, bootstrap, providerCatalog, sourceSelections] =
  await Promise.all([...]);
return { overview, providers, jobs, qualityIssues, bootstrap, providerCatalog, sourceSelections };
```

加载成功后：

```ts
setSourceSelections(snapshot.sourceSelections);
```

- [ ] **Step 4: Render source strategy**

给 `DataSourcePanel` 增加 `sourceSelections` prop。右侧档案面板在“支持的数据项目”后渲染 `SourceStrategyPanel`：

```tsx
<SourceStrategyPanel
  catalog={catalog}
  provider={provider}
  providers={providers}
  savingDatasetCode={savingSourceDatasetCode}
  selections={sourceSelections}
  onPrimaryProviderChange={onPrimaryProviderChange}
/>
```

该面板只展示当前数据源支持且目录里推荐了可选 provider 的数据项目，使用 `Select` 修改主数据源。

- [ ] **Step 5: Verify GREEN**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据源管理页面以工作台方式展示摘要、列表和当前数据源详情"`

Expected: PASS。

### Task 2: 让来源策略保存真实生效

**Files:**
- Modify: `apps/web/src/features/data/data-center.tsx`
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Write the failing test**

新增用例“可以在数据源管理页面切换数据项目主数据源”：

```tsx
renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);
await waitFor(() => {
  expect(screen.getByRole("combobox", { name: "A 股日 K 数据主数据源" })).toBeTruthy();
});
openSelect("A 股日 K 数据主数据源");
fireEvent.click(await screen.findByRole("option", { name: "AKShare" }));
await waitFor(() => {
  expect(apiMocks.saveDataSourceSelections).toHaveBeenCalledWith("access-token", {
    items: [
      {
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        provider_code: "akshare",
        priority: 1,
        is_enabled: true,
        purpose: "primary",
        config: {},
        notes: null,
      },
      {
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        provider_code: "tushare",
        priority: 2,
        is_enabled: true,
        purpose: "fallback",
        config: {},
        notes: null,
      },
    ],
  });
});
```

- [ ] **Step 2: Verify RED**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "可以在数据源管理页面切换数据项目主数据源"`

Expected: FAIL，因为页面尚未调用 `saveDataSourceSelections`。

- [ ] **Step 3: Implement save handler**

在 `DataCenter` 新增 `handleChangeDatasetPrimarySource(datasetCode, providerCode)`：

```ts
const dataset = providerCatalog?.datasets.find((item) => item.code === datasetCode);
const existing = sourceSelections.filter((item) => item.dataset === datasetCode && item.market === dataset?.market && item.is_enabled);
const fallbackCodes = existing.map((item) => item.provider_code).filter((code) => code !== providerCode);
await saveDataSourceSelections(accessToken, {
  items: [providerCode, ...fallbackCodes].map((code, index) => ({
    dataset: datasetCode,
    market: dataset?.market ?? null,
    provider_code: code,
    priority: index + 1,
    is_enabled: true,
    purpose: index === 0 ? "primary" : "fallback",
    config: {},
    notes: null,
  })),
});
```

保存成功后重新拉取 `fetchDataSourceSelections` 和 `fetchDataOverview`，更新状态并 toast 提示。

- [ ] **Step 4: Verify GREEN**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "可以在数据源管理页面切换数据项目主数据源"`

Expected: PASS。

### Task 3: 增加配置表单校验和操作指引

**Files:**
- Modify: `apps/web/src/features/data/data-center.tsx`
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Write the failing test**

新增用例“必填配置为空时阻止保存并提示字段”：

```tsx
renderWithNotifications(<DataCenter accessToken="access-token" workspace="sources" />);
await waitFor(() => {
  expect(screen.getByRole("button", { name: /管理 TuShare Pro/ })).toBeTruthy();
});
fireEvent.click(screen.getByRole("button", { name: /管理 TuShare Pro/ }));
fireEvent.change(screen.getByLabelText("TuShare Pro Token"), { target: { value: "" } });
fireEvent.click(screen.getByRole("button", { name: "保存配置" }));
expect(apiMocks.saveDataProviderConfig).not.toHaveBeenCalled();
expect(screen.getByText("请填写 TuShare Pro Token。")).toBeTruthy();
```

- [ ] **Step 2: Verify RED**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "必填配置为空时阻止保存并提示字段"`

Expected: FAIL，当前表单直接提交空值。

- [ ] **Step 3: Implement validation**

在 `DataCenter` 新增 `providerConfigErrors` state。提交前检查 `configurableProviderFields(catalogProvider).filter((field) => field.required)`，空值时设置错误并 toast：

```ts
setProviderConfigErrors({ [field.key]: `请填写 ${catalogProvider.name} ${field.label}。` });
notify({ message: "请先补全必填配置。", variant: "error" });
return;
```

在 `DataSourcePanel` 的 `Field` 上设置 `data-invalid`，`Input` 设置 `aria-invalid`，并渲染 `FieldError`。

- [ ] **Step 4: Verify GREEN**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx -t "必填配置为空时阻止保存并提示字段"`

Expected: PASS。

### Task 4: 打磨实际运维可用性

**Files:**
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Add next-action guidance**

在右侧档案顶部增加“下一步动作”提示，根据状态给出：

```ts
未注册 -> "先保存配置，再测试连接。"
未测试 -> "配置已保存，请执行测试连接。"
失败/过期 -> "查看失败原因，修正配置后重新测试。"
可用 -> "可作为数据项目主源或备用源。"
```

- [ ] **Step 2: Surface health message**

探活证据区补充“状态说明”，展示 `failure_reason ?? message ?? "暂无说明"`，不再让用户只能看到状态标签。

- [ ] **Step 3: Add tests**

断言 AKShare 显示“可作为数据项目主源或备用源。”；失败源显示失败原因并给出重新测试提示。

- [ ] **Step 4: Verify**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx`

Expected: PASS。

### Task 5: 质量检查和图形化验证

**Files:**
- Modify only if checks reveal issues.

- [ ] **Step 1: Static checks**

Run:

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
git diff --check
```

Expected: all commands exit 0。

- [ ] **Step 2: Chrome verification**

按项目规范使用 Chrome 或 Use Computer 插件验证 `/data` 下数据源管理工作流：

```bash
npm run dev --workspace web -- -p 3002
```

Chrome flow:

```text
/data -> 切换到数据源管理 -> 选择 TuShare Pro -> 空 Token 保存校验 -> 填写 Token -> 测试连接 -> 修改 A 股日 K 主数据源
```

Expected: 页面非空、无框架错误覆盖、无相关 console error、交互状态可见且不发生布局遮挡。

## Self-Review

- Spec coverage: 覆盖配置、探活、来源策略保存、错误反馈、下一步动作和验证闭环。
- Placeholder scan: 无 TODO/TBD 占位。
- Type consistency: 使用已有 `DataProviderCatalogRead`、`DataSourceSelectionRead`、`DataSourceSelectionBulkUpdate`、`ProviderConfigForm` 类型。
- Scope control: 第一阶段不新增后端 API，不改数据库结构，不引入新依赖。
