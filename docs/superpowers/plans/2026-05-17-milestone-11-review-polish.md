# 里程碑 11 复盘中心小整理 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 清理 M11 复盘中心第一版中的硬编码日期和手工输入问题，让用户可以按组合和成交选择完成复盘。

**Architecture:** 不改后端契约，复用已有 `fetchPortfolios`、`fetchTrades`、`fetchDailyReviews`、`fetchPerformanceDaily` 和复盘 API。前端在 `ReviewCenter` 内维护当前组合、当前本地日期和最近成交列表，组合切换时重新加载对应每日复盘和收益归因。

**Tech Stack:** Next.js App Router、React、TypeScript、Vitest、Testing Library。

---

## 当前发布基线

```text
起始分支：main
开发分支：codex/milestone-11-review-polish
M11 合并提交：336c80e 合并：里程碑 11 复盘和收益归因
本地版本标记：v0.12.0 指向 main 上的 M11 发布提交
远端：未推送 main 或标签
未跟踪文件：.vscode/
```

## 文件结构

- Modify: `apps/web/src/features/review/review-center.tsx`
- Modify: `apps/web/src/features/review/review-center.test.tsx`
- Modify: `docs/testing.md`
- Modify: `docs/development_handoff.md`

## 任务 1：动态日期、组合选择和成交选择

- [x] 写失败测试：每日复盘使用当前本地日期，而不是固定 `2026-05-17`。
- [x] 写失败测试：月报生成使用当前本地年份和月份，而不是固定 2026/5。
- [x] 写失败测试：用户可以切换组合，并按当前组合重新加载每日复盘和收益归因。
- [x] 写失败测试：单笔复盘从最近成交下拉选择成交，而不是手工输入成交 ID。
- [x] 写失败测试：最近成交下拉只展示当前组合成交，避免多组合用户选错成交。
- [x] 实现 `formatLocalDate()`，在组件渲染时计算当前本地日期。
- [x] 加载最近成交列表，单笔复盘表单改为成交下拉选择。
- [x] 增加组合下拉选择，组合切换后重新加载每日复盘和收益归因。
- [x] 按当前组合过滤最近成交，并在组合切换时清空旧成交选择。
- [x] 运行任务级验证。

验证：

```bash
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/performance
git diff --check
```

预期结果：

```text
review-center.test.tsx：6 passed
Web Vitest：60 passed
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /reviews 和 /performance
本地 /reviews：HTTP 200
本地 /performance：HTTP 200
dev server 已停止
git diff --check：通过
```

## 自检记录

- Spec coverage：覆盖动态日期、组合选择、成交选择和当前组合成交过滤四个小整理目标。
- Placeholder scan：未保留 TBD/TODO/implement later。
- Type consistency：复用现有 `TradeRead`、`PortfolioRead`、`DailyReviewRead`、`PerformanceDailyRead` 和 `TradeReviewRead` 类型。
