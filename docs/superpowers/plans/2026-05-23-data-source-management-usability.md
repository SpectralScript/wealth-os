# 数据源管理可用性优化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让“数据源管理”从展示型工作台升级为可真实维护连接配置、可安全保存 Token、可执行探活并能指导处置的数据源治理模块。

**Architecture:** 后端继续以 DataHub catalog + provider registry 为中心，补齐配置脱敏、secret 保留、探活证据和非法 provider 防护；前端继续组合 `components/ui` 与 shadcn-ui，围绕“保存配置、测试连接、证据查看、依赖数据项”形成闭环。第一轮先修通 AKShare / TuShare Pro 的真实可用链路，后续再扩展任务重试、批量检查和数据源 SLA。

**Tech Stack:** FastAPI、SQLAlchemy、Pydantic、pytest、Next.js、React、Vitest、Testing Library、shadcn-ui。

---

## 完整优化方案

### 后端优化

- 配置安全：`DataProviderWithHealthRead.config` 不返回 secret 原文，新增 `configured_secret_keys` 表示后端已保存哪些 secret 字段。
- 配置可维护：保存 TuShare Pro 时，如果 `api_token` 留空且数据库已有 Token，则保留旧 Token；如果首次配置没有 Token，则返回降级健康状态并明确提示。
- Provider 边界：`PUT /api/v1/data/providers/{code}/config` 和健康检查只允许 catalog 中的 `tushare`、`akshare`，避免创建前端不可见的历史/任意数据源。
- 探活证据：TuShare 与 AKShare 的健康检查详情统一写入 `probe_api`、`probe_symbol`、`provider_type`、`sample_count` 等可展示字段。
- 响应复用：抽出 provider response builder，保证列表、保存、探活后的刷新逻辑口径一致。

### 前端优化

- Token 交互：密码框不回填真实 Token；已有 Token 时展示“已保存 Token，留空表示沿用”，保存时允许空值沿用。
- 探活证据：在“探活证据”中展示最近失败、探活 API、探活标的、样本数量，让用户能判断测试是否真实执行。
- 操作闭环：保存成功后刷新 provider 记录；测试连接后刷新状态，并在 toast 中展示健康状态、说明和延迟。
- 易用性：AKShare 继续默认可直接测试并自动注册；TuShare Pro 明确“首次需填写 Token，后续留空沿用”。
- UI 合规：页面层继续使用 `Button`、`Field`、`Input`、`Badge`、`Alert`、`EmptyState`、`Separator`，避免业务页原生控件。

### 测试与验收

- API：新增/更新 `apps/api/tests/test_datahub_api.py`，覆盖 secret 脱敏、已保存 Token 留空沿用、未知 provider 拒绝、TuShare 探活证据。
- Web：新增/更新 `apps/web/src/features/data/data-center.test.tsx`，覆盖已有 Token 不回填、留空保存、首次未填 Token 阻断、探活证据展示。
- 验证命令：
  - `uv run pytest tests/test_datahub_api.py::test_configure_provider_filters_config_fields -q`
  - `uv run pytest tests/test_datahub_api.py::test_configure_provider_preserves_existing_secret_without_exposing_it -q`
  - `npm run test --workspace web -- src/features/data/data-center.test.tsx`
  - `npm run lint --workspace web`
  - `npm run typecheck --workspace web`

---

## Task 1: 后端配置安全与可维护性

**Files:**
- Modify: `apps/api/app/schemas/datahub.py`
- Modify: `apps/api/app/api/v1/data.py`
- Modify: `apps/api/app/datahub/providers/tushare_provider.py`
- Test: `apps/api/tests/test_datahub_api.py`

- [ ] **Step 1: Write failing API tests**

```python
def test_configure_provider_preserves_existing_secret_without_exposing_it(monkeypatch) -> None:
    ...
    assert payload["configured_secret_keys"] == ["api_token"]
    assert "api_token" not in payload["config"]
    assert provider.config["api_token"] == "persisted-token"
```

- [ ] **Step 2: Run targeted API tests and verify failure**

Run: `uv run pytest tests/test_datahub_api.py::test_configure_provider_preserves_existing_secret_without_exposing_it -q`

Expected: FAIL because `configured_secret_keys` is not present yet.

- [ ] **Step 3: Implement backend response builder and secret sanitization**

Use helpers equivalent to:

```python
def provider_secret_keys(code: str) -> set[str]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return set()
    return {field.key for field in catalog_item.config_schema if field.secret}
```

- [ ] **Step 4: Add provider code validation**

Return `404` with `未找到数据源。` when `{code}` is not in `PROVIDER_CATALOG_BY_CODE`.

- [ ] **Step 5: Run API tests**

Run: `uv run pytest tests/test_datahub_api.py -q`

Expected: PASS.

## Task 2: 前端 Token 交互和探活证据

**Files:**
- Modify: `apps/web/src/types/datahub.ts`
- Modify: `apps/web/src/features/data/data-format.ts`
- Modify: `apps/web/src/features/data/data-center.tsx`
- Modify: `apps/web/src/features/data/data-source-panel.tsx`
- Test: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Write failing web tests**

```tsx
expect(screen.getByLabelText("TuShare Pro Token")).toHaveValue("");
expect(screen.getByText("已保存 Token，留空表示沿用。")).toBeTruthy();
```

- [ ] **Step 2: Run targeted web test and verify failure**

Run: `npm run test --workspace web -- src/features/data/data-center.test.tsx`

Expected: FAIL because the current UI does not know `configured_secret_keys`.

- [ ] **Step 3: Implement form behavior**

Secret fields use empty input values, rely on `configured_secret_keys` to skip required validation, and send `api_token: ""` so backend preserves the existing Token.

- [ ] **Step 4: Expand health evidence**

Show latest failure, probe API, probe target and sample count from `health.details`.

- [ ] **Step 5: Run frontend checks**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx
npm run lint --workspace web
npm run typecheck --workspace web
```

Expected: PASS.

## 后续分阶段增强

- 阶段 2：增加批量“检查全部数据源”、按数据源展示最近任务和失败重试入口。已完成：新增 `POST /api/v1/data/providers/health-checks`，前端数据源管理支持一键检查全部候选数据源，数据源详情展示最近任务并可用原参数重试失败任务。
- 阶段 3：增加 SLA/stale 规则配置，把健康状态和数据项质量阻断关联起来。已完成：后端 `DataOverview` 增加默认数据项 SLA、`freshness_status`、`freshness_reason`、`stale_after_at` 和 `stale_dataset_count`，超过 SLA 的数据项会进入 `stale` 状态并向数据维度传播；前端数据源详情增加 `SLA 治理` 面板，按当前数据源聚合过期、阻断、降级数据项，并在最近任务中聚合失败原因。
- 阶段 4：为 provider catalog 增加 provider 能力矩阵，支持未来扩展基金、债券、港股、美股和宏观数据源。已完成：后端 `DataProviderCatalogItemRead` 新增 `capabilities`，用结构化字段表达数据项、市场、类别、接入状态、主源/备用源角色、Provider API 和执行方式，并让 `supported_datasets` 从已接入能力自动生成；前端数据源详情新增 `能力矩阵` 表格，区分 `已接入` 与 `规划中`，让未来基金、债券、港股、美股和宏观扩展有可维护入口。
