# 前端工作流中心重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将过散的前端页面收敛为首页、研究、交易、复盘、数据、设置六个工作流中心，并保留旧路径的可访问性。

**Architecture:** 新增轻量级 `WorkflowTabs` 组件，用 URL query `tab` 管理每个中心内的功能切换。页面层只组合现有 feature 组件，不改动 API client 与业务数据结构；旧页面改为跳转到对应中心页和标签页。

**Tech Stack:** Next.js App Router、React 19、Vitest、Testing Library、现有 shadcn-ui 基础组件与 Tailwind 语义 token。

---

### Task 1: 导航收敛

**Files:**
- Modify: `apps/web/src/components/layout/main-shell.tsx`
- Modify: `apps/web/src/components/layout/main-shell.test.tsx`

- [x] **Step 1: 写失败测试**

验证主导航只暴露六个工作流中心，并移除旧的一级/二级导航分组。

```tsx
expect(within(primaryNav).getAllByRole("link")).toHaveLength(6);
expect(within(primaryNav).getByRole("link", { name: "研究" }).getAttribute("href")).toBe("/research");
expect(within(primaryNav).getByRole("link", { name: "交易" }).getAttribute("href")).toBe("/trading");
expect(screen.queryByLabelText("二级导航")).toBeNull();
```

- [x] **Step 2: 运行测试确认失败**

Run: `npm run test -- src/components/layout/main-shell.test.tsx`
Expected: FAIL，因为当前导航仍有 7 个一级入口和二级菜单。

- [x] **Step 3: 修改导航**

将导航改为 `首页 / 研究 / 交易 / 复盘 / 数据 / 设置`，去掉二级下拉菜单状态与外部点击监听。

- [x] **Step 4: 运行测试确认通过**

Run: `npm run test -- src/components/layout/main-shell.test.tsx`
Expected: PASS。

### Task 2: 工作流标签组件

**Files:**
- Create: `apps/web/src/components/layout/workflow-tabs.tsx`
- Create: `apps/web/src/components/layout/workflow-tabs.test.tsx`

- [x] **Step 1: 写失败测试**

验证组件根据当前 `tab` 只渲染一个活动区域，并将标签链接写成 `?tab=<value>`。

```tsx
expect(screen.getByRole("link", { name: "组合" }).getAttribute("href")).toBe("?tab=portfolio");
expect(screen.getByText("组合内容")).toBeTruthy();
expect(screen.queryByText("订单内容")).toBeNull();
```

- [x] **Step 2: 运行测试确认失败**

Run: `npm run test -- src/components/layout/workflow-tabs.test.tsx`
Expected: FAIL，因为组件尚不存在。

- [x] **Step 3: 实现组件**

组件接收 `items`、`activeTab`、`defaultTab`，使用 `Button asChild` 和语义 token 渲染标签导航，只显示活动项内容。

- [x] **Step 4: 运行测试确认通过**

Run: `npm run test -- src/components/layout/workflow-tabs.test.tsx`
Expected: PASS。

### Task 3: 新增工作流中心页

**Files:**
- Create: `apps/web/src/app/(main)/research/page.tsx`
- Create: `apps/web/src/app/(main)/trading/page.tsx`
- Modify: `apps/web/src/app/(main)/reviews/page.tsx`
- Modify: `apps/web/src/app/(main)/data/page.tsx`
- Create: `apps/web/src/app/(main)/settings/page.tsx`

- [x] **Step 1: 写页面组合测试**

通过 mock feature 组件验证每个中心页按标签渲染正确模块。

- [x] **Step 2: 运行测试确认失败**

Run: `npm run test -- src/app/(main)/research/page.test.tsx src/app/(main)/trading/page.test.tsx`
Expected: FAIL，因为中心页尚未实现。

- [x] **Step 3: 实现中心页**

研究中心包含市场规则、证券库、自选股、新闻公告、策略、回测；交易中心包含组合、订单、风险；复盘中心包含复盘和归因；数据中心包含行情同步和行情维护；设置中心包含交易账户、系统状态、会话。

- [x] **Step 4: 运行测试确认通过**

Run: `npm run test -- src/app/(main)/research/page.test.tsx src/app/(main)/trading/page.test.tsx`
Expected: PASS。

### Task 4: 旧路径跳转

**Files:**
- Modify: `apps/web/src/app/(main)/markets/page.tsx`
- Modify: `apps/web/src/app/(main)/watchlists/page.tsx`
- Modify: `apps/web/src/app/(main)/strategies/page.tsx`
- Modify: `apps/web/src/app/(main)/backtests/page.tsx`
- Modify: `apps/web/src/app/(main)/portfolio/page.tsx`
- Modify: `apps/web/src/app/(main)/orders/page.tsx`
- Modify: `apps/web/src/app/(main)/risk/page.tsx`
- Modify: `apps/web/src/app/(main)/performance/page.tsx`
- Modify: `apps/web/src/app/(main)/market-data/page.tsx`
- Modify: `apps/web/src/app/(main)/brokers/page.tsx`
- Modify: `apps/web/src/app/(main)/system/page.tsx`
- Modify: `apps/web/src/app/(main)/settings/sessions/page.tsx`

- [x] **Step 1: 实现 Next.js `redirect`**

旧路径分别跳转到对应中心页，例如 `/performance` -> `/reviews?tab=performance`，`/orders` -> `/trading?tab=orders`。

- [x] **Step 2: 类型检查**

Run: `npm run typecheck`
Expected: PASS。

### Task 5: 全量验证

**Files:**
- Verify only.

- [x] **Step 1: 单测**

Run: `npm run test`
Expected: PASS。

- [x] **Step 2: 静态检查**

Run: `npm run lint`
Expected: PASS。

- [x] **Step 3: 构建**

Run: `npm run build`
Expected: PASS。

- [x] **Step 4: 浏览器检查**

启动开发服务，检查 `/dashboard`、`/research`、`/trading`、`/reviews`、`/data`、`/settings` 首屏无框架报错，标签能切换到目标内容。
