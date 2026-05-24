# 数据项管理工作台重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“数据项管理”重构为简约、真实可用、可维护的数据项工作台，优先帮助用户定位需处理数据项并完成来源、同步、质量和证据闭环。

**Architecture:** 后端继续基于现有 DataHub catalog、provider、selection、job、quality issue 聚合，不新增数据库表；在数据项 catalog 中补齐行动摘要、attention 筛选和计数摘要。前端保留 `DataCenter` 统一加载与操作刷新模型，把 1200 行数据项面板拆成工作台、筛选、队列、详情、同步、质量和技术详情组件，并用纯函数稳定默认选中、筛选和摘要逻辑。

**Tech Stack:** FastAPI、SQLAlchemy、Pydantic、pytest、Next.js、React、TypeScript、Vitest、Testing Library、shadcn-ui、Tailwind semantic tokens。

---

## File Structure

- Modify: `apps/api/app/schemas/datahub.py`
  - 扩展 `DataDimensionCatalogRead` 和 `DataDimensionItemRead` 的工作台字段。
- Modify: `apps/api/app/api/v1/data.py`
  - 增加数据项行动摘要、attention 筛选、catalog 计数、聚合索引。
- Modify: `apps/api/tests/test_datahub_api.py`
  - 覆盖后端数据项行动摘要、筛选摘要和来源防护。
- Modify: `apps/web/src/types/datahub.ts`
  - 同步后端新增字段。
- Create: `apps/web/src/features/data/data-item-model.ts`
  - 数据项工作台纯函数：扁平化、筛选、计数、默认选中、同步数据选择、行动文案兼容。
- Create: `apps/web/src/features/data/data-item-model.test.ts`
  - 覆盖纯函数，替代部分大型页面测试压力。
- Modify: `apps/web/src/features/data/data-dimension-filters.ts`
  - 迁移或 re-export 到新模型，保持旧测试和调用兼容。
- Modify: `apps/web/src/features/data/data-dimension-filters.test.ts`
  - 收敛到兼容性测试，主测试迁移到 `data-item-model.test.ts`。
- Create: `apps/web/src/features/data/data-item-workbench.tsx`
  - 工作台容器，管理筛选、摘要入口、选中数据项、选中 dataset。
- Create: `apps/web/src/features/data/data-item-filters.tsx`
  - 搜索、主要筛选、更多筛选。
- Create: `apps/web/src/features/data/data-item-list.tsx`
  - 左侧数据项队列。
- Create: `apps/web/src/features/data/data-item-detail.tsx`
  - 右侧详情框架和状态诊断。
- Create: `apps/web/src/features/data/data-item-sync-form.tsx`
  - 单 dataset 同步表单。
- Create: `apps/web/src/features/data/data-item-quality-panel.tsx`
  - 质量诊断、质量问题线索和标记处理。
- Create: `apps/web/src/features/data/data-item-technical-details.tsx`
  - 字段和 provider mapping 技术详情。
- Modify: `apps/web/src/features/data/data-item-panel.tsx`
  - 缩小为兼容导出壳，转调 `DataItemWorkbench`。
- Modify: `apps/web/src/features/data/data-center.test.tsx`
  - 更新页面行为测试，覆盖首屏、摘要筛选、单 dataset 同步、技术详情下沉。

---

### Task 1: 后端输出数据项工作台行动摘要

**Files:**
- Modify: `apps/api/app/schemas/datahub.py`
- Modify: `apps/api/app/api/v1/data.py`
- Modify: `apps/api/tests/test_datahub_api.py`

- [ ] **Step 1: Write failing API test for action summary**

在 `apps/api/tests/test_datahub_api.py` 的 `test_data_overview_groups_dataset_status_sources_jobs_and_quality` 中为 `price_volume` 增加断言：

```python
assert price_volume["recommended_action"] == "sync"
assert price_volume["recommended_action_label"] == "补跑同步"
assert price_volume["recommended_action_reason"] == "存在待处理质量问题，建议补跑受影响数据集。"
assert price_volume["can_sync"] is True
assert price_volume["sync_disabled_reason"] is None
assert price_volume["source_health_summary"] == "主源 TuShare Pro 可用，备用源 AKShare 可用。"
```

在同一文件为未配置的 `financial_indicator` 增加查询断言：

```python
response = client.get(
    "/api/v1/data/dimensions",
    headers=auth_headers(tokens),
    params={"q": "财务指标"},
)
payload = response.json()
financial_indicator = next(
    item for category in payload["categories"] for item in category["items"]
    if item["code"] == "financial_indicator"
)
assert financial_indicator["recommended_action"] == "configure_source"
assert financial_indicator["recommended_action_label"] == "配置主源"
assert financial_indicator["recommended_action_reason"] == "当前数据项尚未配置主数据源。"
assert financial_indicator["can_sync"] is False
assert financial_indicator["sync_disabled_reason"] == "请先配置主数据源。"
```

- [ ] **Step 2: Run backend test to verify RED**

Run:

```bash
uv run pytest tests/test_datahub_api.py::test_data_overview_groups_dataset_status_sources_jobs_and_quality -q
```

Expected: FAIL，提示 `recommended_action` 等字段不存在。

- [ ] **Step 3: Extend schemas**

在 `apps/api/app/schemas/datahub.py` 的 `DataDimensionItemRead` 中加入：

```python
recommended_action: str = "none"
recommended_action_label: str = "无需处理"
recommended_action_reason: str = "当前数据项可用。"
can_sync: bool = False
sync_disabled_reason: str | None = "请先配置主数据源。"
source_health_summary: str = "尚未配置主数据源。"
```

- [ ] **Step 4: Implement backend action helpers**

在 `apps/api/app/api/v1/data.py` 中新增纯函数：

```python
def build_dimension_action_summary(
    *,
    item_status: str,
    primary_provider_name: str | None,
    open_issue_count: int,
    latest_job: DataJob | None,
    linked_datasets: list[DataOverviewDatasetRead],
) -> tuple[str, str, str, bool, str | None]:
    if not primary_provider_name or item_status == "not_configured":
        return (
            "configure_source",
            "配置主源",
            "当前数据项尚未配置主数据源。",
            False,
            "请先配置主数据源。",
        )
    if item_status in {"blocked", "failed"}:
        return (
            "check_source",
            "检查数据源",
            "当前数据项存在阻断或失败状态，请先查看数据源健康和最近失败任务。",
            False,
            "当前状态不适合直接同步，请先处理失败原因。",
        )
    if open_issue_count > 0 or item_status in {"degraded", "stale"}:
        return (
            "sync",
            "补跑同步",
            "存在待处理质量问题，建议补跑受影响数据集。",
            True,
            None,
        )
    if latest_job and latest_job.status not in {"completed", "queued", "running"}:
        return (
            "review_latest_job",
            "复查任务",
            "最近同步任务没有成功完成，请查看任务错误后重试。",
            True,
            None,
        )
    return ("none", "无需处理", "当前数据项可用。", True, None)
```

同时新增来源健康摘要函数：

```python
def build_dimension_source_health_summary(
    *,
    primary_provider_name: str | None,
    sources: list[DataDimensionSourceRead],
) -> str:
    if not primary_provider_name:
        return "尚未配置主数据源。"
    source_parts = []
    for source in sources:
        role_text = "主源" if source.configured else "备用源"
        status_text = "可用" if (source.health_status or "").upper() == "OK" else "需检查"
        source_parts.append(f"{role_text} {source.name} {status_text}")
    return "，".join(source_parts) + "。" if source_parts else f"主源 {primary_provider_name} 已配置。"
```

- [ ] **Step 5: Wire action fields in `build_dimension_item`**

在 `build_dimension_item` 里先生成 `sources` 和 action tuple，再传入 `DataDimensionItemRead`：

```python
sources = build_dimension_sources(
    dimension,
    provider_by_code=provider_by_code,
    health_by_provider=health_by_provider,
    selections=selections,
)
primary_provider_name_value = (
    primary_dataset.primary_provider_name if primary_dataset is not None else None
)
(
    recommended_action,
    recommended_action_label,
    recommended_action_reason,
    can_sync,
    sync_disabled_reason,
) = build_dimension_action_summary(
    item_status=status,
    primary_provider_name=primary_provider_name_value,
    open_issue_count=len(dimension_issues),
    latest_job=latest_job,
    linked_datasets=linked_datasets,
)
```

并在返回模型中设置：

```python
recommended_action=recommended_action,
recommended_action_label=recommended_action_label,
recommended_action_reason=recommended_action_reason,
can_sync=can_sync,
sync_disabled_reason=sync_disabled_reason,
source_health_summary=build_dimension_source_health_summary(
    primary_provider_name=primary_provider_name_value,
    sources=sources,
),
sources=sources,
```

- [ ] **Step 6: Run backend test to verify GREEN**

Run:

```bash
uv run pytest tests/test_datahub_api.py::test_data_overview_groups_dataset_status_sources_jobs_and_quality -q
```

Expected: PASS。

- [ ] **Step 7: Commit backend action summary**

```bash
git add apps/api/app/schemas/datahub.py apps/api/app/api/v1/data.py apps/api/tests/test_datahub_api.py
git commit -m "feat(data): 增加数据项工作台行动摘要"
```

---

### Task 2: 后端增强数据项筛选语义和 catalog 计数

**Files:**
- Modify: `apps/api/app/schemas/datahub.py`
- Modify: `apps/api/app/api/v1/data.py`
- Modify: `apps/api/tests/test_datahub_api.py`
- Modify: `apps/web/src/types/datahub.ts`

- [ ] **Step 1: Write failing tests for attention and counts**

在 `test_data_dimensions_endpoint_supports_filters` 中增加：

```python
attention_response = client.get(
    "/api/v1/data/dimensions",
    headers=auth_headers(tokens),
    params={"status_filter": "attention"},
)
```

并在已有断言后增加：

```python
assert attention_response.status_code == 200
attention_payload = attention_response.json()
assert attention_payload["total_count"] >= attention_payload["filtered_count"] >= 1
assert attention_payload["status_counts"]["attention"] >= 1
assert {
    item["code"]
    for category in attention_payload["categories"]
    for item in category["items"]
} == {"price_volume"}
assert all(
    item["status"] in {"blocked", "degraded", "failed", "stale"}
    for category in attention_payload["categories"]
    for item in category["items"]
)
```

- [ ] **Step 2: Verify RED**

Run:

```bash
uv run pytest tests/test_datahub_api.py::test_data_dimensions_endpoint_supports_filters -q
```

Expected: FAIL，`DataDimensionCatalogRead` 没有计数字段，且 `attention` 不匹配单个状态。

- [ ] **Step 3: Extend catalog schema**

在 `apps/api/app/schemas/datahub.py` 加入：

```python
class DataDimensionStatusCountsRead(BaseModel):
    total: int = 0
    ready: int = 0
    attention: int = 0
    not_configured: int = 0


class DataDimensionCatalogRead(BaseModel):
    categories: list[DataDimensionCategoryRead]
    total_count: int = 0
    filtered_count: int = 0
    status_counts: DataDimensionStatusCountsRead = Field(
        default_factory=DataDimensionStatusCountsRead
    )
```

- [ ] **Step 4: Implement count helpers**

在 `apps/api/app/api/v1/data.py` 新增：

```python
ATTENTION_DIMENSION_STATUSES = {"blocked", "degraded", "failed", "stale"}


def count_dimension_items(categories: list[DataDimensionCategoryRead]) -> int:
    return sum(len(category.items) for category in categories)


def build_dimension_status_counts(
    categories: list[DataDimensionCategoryRead],
) -> DataDimensionStatusCountsRead:
    items = [item for category in categories for item in category.items]
    return DataDimensionStatusCountsRead(
        total=len(items),
        ready=sum(1 for item in items if item.status == "ready"),
        attention=sum(1 for item in items if item.status in ATTENTION_DIMENSION_STATUSES),
        not_configured=sum(1 for item in items if item.status == "not_configured"),
    )
```

- [ ] **Step 5: Populate counts in catalog builders**

在 `build_dimension_catalog` 返回前设置：

```python
return DataDimensionCatalogRead(
    categories=categories,
    total_count=count_dimension_items(categories),
    filtered_count=count_dimension_items(categories),
    status_counts=build_dimension_status_counts(categories),
)
```

在 `filter_dimension_catalog` 中保留过滤前总数：

```python
total_count = catalog.total_count or count_dimension_items(catalog.categories)
...
return DataDimensionCatalogRead(
    categories=categories,
    total_count=total_count,
    filtered_count=count_dimension_items(categories),
    status_counts=build_dimension_status_counts(categories),
)
```

- [ ] **Step 6: Support `status_filter=attention`**

调整 `dimension_matches_filters`：

```python
if status_filter == "attention" and item.status not in ATTENTION_DIMENSION_STATUSES:
    return False
if status_filter and status_filter != "attention" and item.status != status_filter:
    return False
```

- [ ] **Step 7: Update frontend types**

在 `apps/web/src/types/datahub.ts` 增加：

```ts
export type DataDimensionStatusCountsRead = {
  total: number;
  ready: number;
  attention: number;
  not_configured: number;
};

export type DataDimensionCatalogRead = {
  categories: DataDimensionCategoryRead[];
  total_count: number;
  filtered_count: number;
  status_counts: DataDimensionStatusCountsRead;
};
```

并在 `DataDimensionItemRead` 加入 Task 1 的新增字段：

```ts
recommended_action: string;
recommended_action_label: string;
recommended_action_reason: string;
can_sync: boolean;
sync_disabled_reason: string | null;
source_health_summary: string;
```

- [ ] **Step 8: Verify backend and type consumers**

Run:

```bash
uv run pytest tests/test_datahub_api.py::test_data_dimensions_endpoint_supports_filters -q
npm run typecheck --workspace web
```

Expected: PASS。

- [ ] **Step 9: Commit catalog filtering**

```bash
git add apps/api/app/schemas/datahub.py apps/api/app/api/v1/data.py apps/api/tests/test_datahub_api.py apps/web/src/types/datahub.ts
git commit -m "feat(data): 增强数据项筛选摘要"
```

---

### Task 3: 新增数据项工作台纯函数并迁移筛选逻辑

**Files:**
- Create: `apps/web/src/features/data/data-item-model.ts`
- Create: `apps/web/src/features/data/data-item-model.test.ts`
- Modify: `apps/web/src/features/data/data-dimension-filters.ts`
- Modify: `apps/web/src/features/data/data-dimension-filters.test.ts`

- [ ] **Step 1: Write failing model tests**

创建 `apps/web/src/features/data/data-item-model.test.ts`，覆盖默认选中、摘要筛选、更多筛选和 dataset 选择：

```ts
import { describe, expect, it } from "vitest";
import type { DataDimensionCategoryRead, DataOverviewDatasetRead } from "@/types/datahub";
import {
  allCategoriesValue,
  allImportancesValue,
  allIssueTypesValue,
  allQualityStatusesValue,
  allStatusesValue,
  buildDataItemQueueCounts,
  defaultDataItemFilterState,
  filterDimensionItems,
  flattenDimensionItems,
  firstDatasetCodeForDimension,
  selectedDimensionCodeForItems,
} from "./data-item-model";

const categories = [
  {
    code: "stock_market",
    name: "股票行情",
    description: "行情类数据项。",
    items: [
      {
        code: "price_volume",
        name: "价格成交量",
        description: "日线行情。",
        importance: "核心",
        cadence: "日频",
        status: "degraded",
        status_reason: "存在待处理质量问题。",
        dataset_codes: ["cn_a_daily_bars", "hk_daily_bars"],
        dataset_names: ["A 股日 K 数据", "港股日 K 数据"],
        primary_provider_code: "tushare",
        primary_provider_name: "TuShare Pro",
        fallback_provider_codes: ["akshare"],
        fallback_provider_names: ["AKShare"],
        latest_job: null,
        open_quality_issue_count: 1,
        quality_summary: {
          open_issue_count: 1,
          worst_severity: "warning",
          issue_types: ["STALE_DATA"],
          affected_datasets: ["cn_a_daily_bars"],
          affected_symbols: ["600000.SH"],
          latest_issue_at: "2026-05-16",
          suggested_action: "sync",
          blocking: false,
        },
        recommended_action: "sync",
        recommended_action_label: "补跑同步",
        recommended_action_reason: "存在待处理质量问题，建议补跑受影响数据集。",
        can_sync: true,
        sync_disabled_reason: null,
        source_health_summary: "主源 TuShare Pro 可用，备用源 AKShare 可用。",
        latest_updated_at: null,
        update_trigger: "定时任务",
        update_frequency: "日频",
        schema_version: "v1",
        primary_key: ["instrument_code", "trade_date"],
        time_field: "trade_date",
        schema_fields: [],
        provider_mappings: [],
        sources: [],
      },
      {
        code: "financial_indicator",
        name: "财务指标",
        description: "财务指标。",
        importance: "重要",
        cadence: "季频",
        status: "not_configured",
        status_reason: "尚未选择主数据源。",
        dataset_codes: ["cn_a_finance_basic"],
        dataset_names: ["A 股基础财务"],
        primary_provider_code: null,
        primary_provider_name: null,
        fallback_provider_codes: [],
        fallback_provider_names: [],
        latest_job: null,
        open_quality_issue_count: 0,
        quality_summary: {
          open_issue_count: 0,
          worst_severity: null,
          issue_types: [],
          affected_datasets: [],
          affected_symbols: [],
          latest_issue_at: null,
          suggested_action: "configure_source",
          blocking: false,
        },
        recommended_action: "configure_source",
        recommended_action_label: "配置主源",
        recommended_action_reason: "当前数据项尚未配置主数据源。",
        can_sync: false,
        sync_disabled_reason: "请先配置主数据源。",
        source_health_summary: "尚未配置主数据源。",
        latest_updated_at: null,
        update_trigger: "手动",
        update_frequency: "季频",
        schema_version: "v1",
        primary_key: ["instrument_code", "period"],
        time_field: "period",
        schema_fields: [],
        provider_mappings: [],
        sources: [],
      },
    ],
  },
] satisfies DataDimensionCategoryRead[];

const datasets = [
  { code: "cn_a_daily_bars", name: "A 股日 K 数据" },
  { code: "hk_daily_bars", name: "港股日 K 数据" },
] as DataOverviewDatasetRead[];

describe("data item model", () => {
  it("defaults to attention queue and first actionable item", () => {
    const items = flattenDimensionItems(categories);
    const filters = defaultDataItemFilterState();

    expect(filters.statusFilter).toBe("attention");
    expect(selectedDimensionCodeForItems(items, null)).toBe("price_volume");
  });

  it("counts queue summary actions", () => {
    const counts = buildDataItemQueueCounts(flattenDimensionItems(categories));

    expect(counts).toEqual({
      total: 2,
      attention: 1,
      notConfigured: 1,
      withIssues: 1,
    });
  });

  it("filters by more filters without losing category context", () => {
    const filtered = filterDimensionItems(flattenDimensionItems(categories), {
      categoryFilter: allCategoriesValue,
      importanceFilter: "重要",
      issueTypeFilter: allIssueTypesValue,
      qualityStatusFilter: allQualityStatusesValue,
      query: "",
      statusFilter: allStatusesValue,
    });

    expect(filtered.map(({ item }) => item.code)).toEqual(["financial_indicator"]);
  });

  it("picks the first available dataset for selected dimension", () => {
    expect(firstDatasetCodeForDimension(categories[0].items[0], datasets)).toBe("cn_a_daily_bars");
  });
});
```

- [ ] **Step 2: Verify RED**

Run:

```bash
npm run test --workspace web -- src/features/data/data-item-model.test.ts
```

Expected: FAIL，文件和函数不存在。

- [ ] **Step 3: Implement `data-item-model.ts`**

实现从 `data-dimension-filters.ts` 迁出的纯函数，并新增默认筛选、队列计数和选中项逻辑：

```ts
import type {
  DataDimensionCategoryRead,
  DataDimensionItemRead,
  DataOverviewDatasetRead,
} from "@/types/datahub";

export type DimensionListItem = {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
};

export type DataItemFilterState = {
  query: string;
  categoryFilter: string;
  statusFilter: string;
  importanceFilter: string;
  qualityStatusFilter: string;
  issueTypeFilter: string;
};

export const allCategoriesValue = "__all_categories";
export const allImportancesValue = "__all_importances";
export const allIssueTypesValue = "__all_issue_types";
export const allQualityStatusesValue = "__all_quality_statuses";
export const allStatusesValue = "__all_statuses";

export function defaultDataItemFilterState(): DataItemFilterState {
  return {
    query: "",
    categoryFilter: allCategoriesValue,
    statusFilter: "attention",
    importanceFilter: allImportancesValue,
    qualityStatusFilter: allQualityStatusesValue,
    issueTypeFilter: allIssueTypesValue,
  };
}

export function flattenDimensionItems(categories: DataDimensionCategoryRead[]): DimensionListItem[] {
  return categories.flatMap((category) => category.items.map((item) => ({ category, item })));
}

export function filterDimensionItems(items: DimensionListItem[], filters: DataItemFilterState) {
  const normalizedQuery = filters.query.trim().toLowerCase();
  return items.filter(({ category, item }) => {
    if (filters.categoryFilter !== allCategoriesValue && category.code !== filters.categoryFilter) {
      return false;
    }
    if (filters.importanceFilter !== allImportancesValue && item.importance !== filters.importanceFilter) {
      return false;
    }
    if (!matchesQualityStatus(item, filters.qualityStatusFilter)) {
      return false;
    }
    if (!matchesIssueType(item, filters.issueTypeFilter)) {
      return false;
    }
    if (filters.statusFilter === "attention" && !isAttentionStatus(item.status)) {
      return false;
    }
    if (
      filters.statusFilter !== allStatusesValue &&
      filters.statusFilter !== "attention" &&
      item.status !== filters.statusFilter
    ) {
      return false;
    }
    return !normalizedQuery || buildDimensionSearchText(category, item).includes(normalizedQuery);
  });
}

export function buildDataItemQueueCounts(items: DimensionListItem[]) {
  return {
    total: items.length,
    attention: items.filter(({ item }) => isAttentionStatus(item.status)).length,
    notConfigured: items.filter(({ item }) => item.status === "not_configured").length,
    withIssues: items.filter(({ item }) => qualitySummaryForItem(item).open_issue_count > 0).length,
  };
}

export function selectedDimensionCodeForItems(items: DimensionListItem[], currentCode: string | null) {
  if (currentCode && items.some(({ item }) => item.code === currentCode)) {
    return currentCode;
  }
  return items[0]?.item.code ?? null;
}

export function firstDatasetCodeForDimension(
  item: DataDimensionItemRead,
  datasets: DataOverviewDatasetRead[],
) {
  const datasetCodes = new Set(item.dataset_codes);
  return datasets.find((dataset) => datasetCodes.has(dataset.code))?.code ?? item.dataset_codes[0] ?? null;
}

export function isAttentionStatus(status: string) {
  return ["blocked", "degraded", "failed", "stale"].includes(status);
}
```

继续迁入现有 `matchesQualityStatus`、`matchesIssueType`、`qualitySummaryForItem`、`buildDimensionSearchText` 和 `buildDimensionStatusCounts`。

- [ ] **Step 4: Keep compatibility re-export**

将 `apps/web/src/features/data/data-dimension-filters.ts` 改成：

```ts
export {
  allCategoriesValue,
  allImportancesValue,
  allIssueTypesValue,
  allQualityStatusesValue,
  allStatusesValue,
  buildDimensionStatusCounts,
  filterDimensionItems,
  flattenDimensionItems,
} from "./data-item-model";

export type { DimensionListItem } from "./data-item-model";
```

- [ ] **Step 5: Verify model and legacy tests**

Run:

```bash
npm run test --workspace web -- src/features/data/data-item-model.test.ts src/features/data/data-dimension-filters.test.ts
```

Expected: PASS。

- [ ] **Step 6: Commit frontend model**

```bash
git add apps/web/src/features/data/data-item-model.ts apps/web/src/features/data/data-item-model.test.ts apps/web/src/features/data/data-dimension-filters.ts apps/web/src/features/data/data-dimension-filters.test.ts
git commit -m "test(data): 抽出数据项工作台模型"
```

---

### Task 4: 拆分数据项工作台组件并保持现有行为

**Files:**
- Create: `apps/web/src/features/data/data-item-workbench.tsx`
- Create: `apps/web/src/features/data/data-item-filters.tsx`
- Create: `apps/web/src/features/data/data-item-list.tsx`
- Create: `apps/web/src/features/data/data-item-detail.tsx`
- Create: `apps/web/src/features/data/data-item-sync-form.tsx`
- Create: `apps/web/src/features/data/data-item-quality-panel.tsx`
- Create: `apps/web/src/features/data/data-item-technical-details.tsx`
- Modify: `apps/web/src/features/data/data-item-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Add failing UI assertions for redesigned structure**

更新 `默认展示可检索、可操作的数据项管理工作台`：

```ts
expect(screen.getByRole("button", { name: "需处理 1" })).toBeTruthy();
expect(screen.getByRole("button", { name: "未配置 1" })).toBeTruthy();
expect(screen.getByRole("button", { name: "有质量问题 1" })).toBeTruthy();
expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
expect(screen.getByRole("button", { name: "更多筛选" })).toBeTruthy();
expect(screen.queryByRole("combobox", { name: "重要级别" })).toBeNull();
expect(screen.getByRole("heading", { name: "同步操作" })).toBeTruthy();
expect(screen.getByRole("combobox", { name: "同步数据" })).toBeTruthy();
expect(screen.queryByRole("heading", { name: "字段与来源映射" })).toBeNull();
expect(screen.getByRole("button", { name: "查看技术详情" })).toBeTruthy();
```

新增点击技术详情断言：

```ts
fireEvent.click(screen.getByRole("button", { name: "查看技术详情" }));
expect(screen.getByRole("heading", { name: "字段与来源映射" })).toBeTruthy();
```

- [ ] **Step 2: Verify RED**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "默认展示可检索"
```

Expected: FAIL，摘要按钮、单 dataset 同步和技术详情下沉尚不存在。

- [ ] **Step 3: Create `data-item-workbench.tsx` container**

从现有 `DataItemPanel` 迁移 props，并让 `DataItemPanel` 成为薄壳：

```tsx
export function DataItemPanel(props: DataItemPanelProps) {
  return <DataItemWorkbench {...props} />;
}
```

`DataItemWorkbench` 管理：

```tsx
const [filters, setFilters] = useState(defaultDataItemFilterState);
const [selectedItemCode, setSelectedItemCode] = useState<string | null>(initialItemCode);
const [selectedDatasetCode, setSelectedDatasetCode] = useState<string | null>(null);
const allItems = useMemo(() => flattenDimensionItems(overview?.dimensions ?? []), [overview]);
const filteredItems = useMemo(() => filterDimensionItems(allItems, filters), [allItems, filters]);
const queueCounts = useMemo(() => buildDataItemQueueCounts(allItems), [allItems]);
```

选中项 effect：

```tsx
useEffect(() => {
  setSelectedItemCode((current) => selectedDimensionCodeForItems(filteredItems, current));
}, [filteredItems]);

useEffect(() => {
  if (initialItemCode && allItems.some(({ item }) => item.code === initialItemCode)) {
    setSelectedItemCode(initialItemCode);
    setFilters((current) => ({ ...current, statusFilter: allStatusesValue }));
  }
}, [allItems, initialItemCode]);
```

- [ ] **Step 4: Create `data-item-filters.tsx`**

实现 `DataItemQueueSummary` 和 `DataItemFilters`：

```tsx
type QueueFilter = "all" | "attention" | "not_configured" | "with_issues";

function queueFilterToState(filter: QueueFilter, current: DataItemFilterState): DataItemFilterState {
  if (filter === "all") {
    return { ...current, statusFilter: allStatusesValue, qualityStatusFilter: allQualityStatusesValue };
  }
  if (filter === "with_issues") {
    return { ...current, statusFilter: allStatusesValue, qualityStatusFilter: "with_issues" };
  }
  return { ...current, statusFilter: filter, qualityStatusFilter: allQualityStatusesValue };
}
```

“更多筛选”使用 `Button` 控制 `showMoreFilters`，展开后再渲染重要级别、质量状态、问题类型，不新增 UI 依赖。

- [ ] **Step 5: Create `data-item-list.tsx`**

迁出现有 `DimensionListButton`，改文案为更短的队列项：

```tsx
<span className="truncate">主源：{item.primary_provider_name ?? "未配置"}</span>
<span className="truncate">最新：{formatDateTime(item.latest_job?.finished_at ?? item.latest_updated_at)}</span>
```

保留 `StatusPill`、`Badge`、`Button variant="outline"`。

- [ ] **Step 6: Create `data-item-detail.tsx`**

重排右侧详情：

```tsx
<DataItemStatusDiagnosis item={item} />
<DataItemSourcePanel item={item} ... />
<DataItemSyncSection selectedDatasetCode={selectedDatasetCode} ... />
<DataItemQualityPanel item={item} qualityIssues={qualityIssues} ... />
<LatestJobEvidence item={item} />
<DataItemTechnicalDetails item={item} />
```

状态诊断优先使用后端字段：

```tsx
<p className="text-sm font-semibold text-foreground">{item.recommended_action_label}</p>
<p className="text-sm leading-6 text-muted-foreground">{item.recommended_action_reason}</p>
<p className="text-xs leading-5 text-muted-foreground">{item.source_health_summary}</p>
```

- [ ] **Step 7: Create `data-item-sync-form.tsx`**

从现有 `DatasetSyncForm` 迁出。同步区先选择 dataset：

```tsx
<Field>
  <FieldLabel htmlFor={`sync-dataset-${item.code}`}>同步数据</FieldLabel>
  <Select onValueChange={onSelectedDatasetChange} value={selectedDatasetCode ?? ""}>
    <SelectTrigger aria-label="同步数据" id={`sync-dataset-${item.code}`}>
      <SelectValue placeholder="选择同步数据" />
    </SelectTrigger>
    <SelectContent>
      <SelectGroup>
        {datasets.map((dataset) => (
          <SelectItem key={dataset.code} value={dataset.code}>
            {dataset.name}
          </SelectItem>
        ))}
      </SelectGroup>
    </SelectContent>
  </Select>
</Field>
```

只渲染当前选中 dataset 的 `DatasetSyncForm`。当 `item.can_sync === false` 时，展示 `sync_disabled_reason` 并禁用提交按钮。

- [ ] **Step 8: Create quality and technical detail components**

`data-item-quality-panel.tsx` 迁出 `DimensionQualityDiagnosis`、`QualityIssueCard` 和质量摘要文案。

`data-item-technical-details.tsx` 使用本地 state：

```tsx
const [isOpen, setIsOpen] = useState(false);
return (
  <section className="flex flex-col gap-3">
    <Button onClick={() => setIsOpen((current) => !current)} type="button" variant="outline">
      {isOpen ? "收起技术详情" : "查看技术详情"}
    </Button>
    {isOpen ? <TechnicalContent item={item} /> : null}
  </section>
);
```

- [ ] **Step 9: Verify focused UI test**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "默认展示可检索"
```

Expected: PASS。

- [ ] **Step 10: Commit component split**

```bash
git add apps/web/src/features/data/data-item-*.tsx apps/web/src/features/data/data-item-panel.tsx apps/web/src/features/data/data-center.test.tsx
git commit -m "feat(data): 重构数据项工作台组件"
```

---

### Task 5: 收敛工作台交互并打通单 dataset 同步体验

**Files:**
- Modify: `apps/web/src/features/data/data-item-workbench.tsx`
- Modify: `apps/web/src/features/data/data-item-sync-form.tsx`
- Modify: `apps/web/src/features/data/data-item-detail.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: Add failing tests for summary filters and single dataset sync**

新增测试：

```ts
it("数据项摘要入口可以快速切换队列", async () => {
  renderWithNotifications(<DataCenter accessToken="access-token" />);
  await waitFor(() => {
    expect(screen.getByRole("button", { name: "未配置 1" })).toBeTruthy();
  });

  fireEvent.click(screen.getByRole("button", { name: "未配置 1" }));

  expect(screen.getByText("当前显示 1 / 5 个数据项")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "财务指标" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "价格成交量" })).toBeNull();
});
```

新增单 dataset 同步测试：

```ts
it("数据项同步区只展示当前选择的同步数据", async () => {
  renderWithNotifications(<DataCenter accessToken="access-token" />);
  await waitFor(() => {
    expect(screen.getByRole("combobox", { name: "同步数据" })).toBeTruthy();
  });

  expect(screen.getByRole("button", { name: "A 股日 K 数据立即同步" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "港股日 K 数据创建排队任务" })).toBeNull();

  openSelect("同步数据");
  fireEvent.click(screen.getByRole("option", { name: "港股日 K 数据" }));

  expect(screen.queryByRole("button", { name: "A 股日 K 数据立即同步" })).toBeNull();
  expect(screen.getByRole("button", { name: /港股日 K 数据/ })).toBeTruthy();
});
```

- [ ] **Step 2: Verify RED**

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx -t "数据项"
```

Expected: FAIL，摘要入口和单 dataset 同步行为未全部满足。

- [ ] **Step 3: Implement summary queue filter**

在 `DataItemWorkbench` 中传入：

```tsx
onQueueFilterChange={(queueFilter) => {
  setFilters((current) => queueFilterToFilterState(queueFilter, current));
}}
```

`queueFilterToFilterState` 放在 `data-item-model.ts` 并测试：

```ts
export function queueFilterToFilterState(
  queueFilter: "all" | "attention" | "not_configured" | "with_issues",
  current: DataItemFilterState,
): DataItemFilterState {
  if (queueFilter === "all") {
    return { ...current, statusFilter: allStatusesValue, qualityStatusFilter: allQualityStatusesValue };
  }
  if (queueFilter === "with_issues") {
    return { ...current, statusFilter: allStatusesValue, qualityStatusFilter: "with_issues" };
  }
  return { ...current, statusFilter: queueFilter, qualityStatusFilter: allQualityStatusesValue };
}
```

- [ ] **Step 4: Reset selected dataset when item changes**

在 `DataItemWorkbench` 增加：

```tsx
useEffect(() => {
  if (!selected?.item) {
    setSelectedDatasetCode(null);
    return;
  }
  setSelectedDatasetCode((current) => {
    if (current && selected.item.dataset_codes.includes(current)) {
      return current;
    }
    return firstDatasetCodeForDimension(selected.item, overview?.datasets ?? []);
  });
}, [overview?.datasets, selected?.item]);
```

- [ ] **Step 5: Disable sync when backend says cannot sync**

在 `DatasetSyncForm` submit button 增加：

```tsx
const canSubmit = Boolean(
  itemCanSync &&
    onRunDataJob &&
    canRunManualSync({
      ...currentForm,
      providerCode: selectedProviderCode,
      executionMode,
    }),
);
```

并在同步区顶部展示：

```tsx
{!item.can_sync && item.sync_disabled_reason ? (
  <Alert>
    <AlertDescription>{item.sync_disabled_reason}</AlertDescription>
  </Alert>
) : null}
```

- [ ] **Step 6: Verify interaction tests**

Run:

```bash
npm run test --workspace web -- src/features/data/data-item-model.test.ts src/features/data/data-center.test.tsx -t "数据项"
```

Expected: PASS。

- [ ] **Step 7: Commit interaction refinements**

```bash
git add apps/web/src/features/data/data-item-*.ts apps/web/src/features/data/data-item-*.tsx apps/web/src/features/data/data-center.test.tsx
git commit -m "feat(data): 收敛数据项工作台交互"
```

---

### Task 6: 优化后端聚合索引并保持 API 行为

**Files:**
- Modify: `apps/api/app/api/v1/data.py`
- Modify: `apps/api/tests/test_datahub_api.py`

- [ ] **Step 1: Add regression test for filtered catalog stability**

在 `test_data_dimensions_endpoint_supports_filters` 增加多条件组合：

```python
combined_response = client.get(
    "/api/v1/data/dimensions",
    headers=auth_headers(tokens),
    params={
        "status_filter": "attention",
        "quality_status": "with_issues",
        "issue_type": "STALE_DATA",
    },
)
combined_payload = combined_response.json()
assert combined_payload["filtered_count"] == 1
assert [
    item["code"]
    for category in combined_payload["categories"]
    for item in category["items"]
] == ["price_volume"]
```

- [ ] **Step 2: Verify baseline GREEN before refactor**

Run:

```bash
uv run pytest tests/test_datahub_api.py::test_data_dimensions_endpoint_supports_filters -q
```

Expected: PASS。这个测试先作为重构护栏。

- [ ] **Step 3: Add DataHub indexes**

在 `apps/api/app/api/v1/data.py` 新增：

```python
@dataclass(frozen=True)
class DataHubAggregationIndexes:
    dataset_by_code: dict[str, DataOverviewDatasetRead]
    jobs_by_dataset: dict[str, list[DataJob]]
    issues_by_dataset: dict[str, list[DataQualityIssue]]
    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]]
```

新增构建函数：

```python
def build_datahub_aggregation_indexes(
    *,
    datasets: list[DataOverviewDatasetRead],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
    selections: list[DataSourceSelection],
) -> DataHubAggregationIndexes:
    jobs_by_dataset: dict[str, list[DataJob]] = {}
    for job in jobs:
        jobs_by_dataset.setdefault(job.dataset, []).append(job)

    issues_by_dataset: dict[str, list[DataQualityIssue]] = {}
    for issue in open_issues:
        issues_by_dataset.setdefault(issue.dataset, []).append(issue)

    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]] = {}
    for selection in selections:
        selections_by_dataset.setdefault((selection.dataset, selection.market), []).append(selection)

    return DataHubAggregationIndexes(
        dataset_by_code={dataset.code: dataset for dataset in datasets},
        jobs_by_dataset=jobs_by_dataset,
        issues_by_dataset=issues_by_dataset,
        selections_by_dataset=selections_by_dataset,
    )
```

- [ ] **Step 4: Use indexes in dimension builders**

调整 `build_dimension_catalog` 签名，传入 `indexes`：

```python
indexes = build_datahub_aggregation_indexes(
    datasets=datasets,
    jobs=jobs,
    open_issues=open_issues,
    selections=selections,
)
```

`build_dimension_item` 中替换反复扫描：

```python
linked_datasets = [
    indexes.dataset_by_code[dataset_code]
    for dataset_code in dimension.dataset_codes
    if dataset_code in indexes.dataset_by_code
]
dimension_issues = [
    issue
    for dataset_code in dimension.dataset_codes
    for issue in indexes.issues_by_dataset.get(dataset_code, [])
]
latest_job = latest_dimension_job_from_index(dimension, indexes.jobs_by_dataset)
```

新增：

```python
def latest_dimension_job_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> DataJob | None:
    jobs = [
        job
        for dataset_code in dimension.dataset_codes
        for job in jobs_by_dataset.get(dataset_code, [])
    ]
    return max(jobs, key=lambda job: job.created_at, default=None)
```

- [ ] **Step 5: Verify backend suite**

Run:

```bash
uv run pytest tests/test_datahub_api.py -q
```

Expected: PASS。

- [ ] **Step 6: Commit aggregation refactor**

```bash
git add apps/api/app/api/v1/data.py apps/api/tests/test_datahub_api.py
git commit -m "refactor(data): 优化数据项聚合索引"
```

---

### Task 7: 全量验证、UI 规范扫描和图形化烟测

**Files:**
- Modify only if checks reveal issues.

- [ ] **Step 1: Run backend verification**

```bash
uv run pytest tests/test_datahub_api.py -q
```

Expected: PASS。

- [ ] **Step 2: Run frontend unit checks**

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
```

Expected: PASS。

- [ ] **Step 3: Run build**

```bash
npm run build --workspace web
```

Expected: PASS。

- [ ] **Step 4: Scan UI guideline violations**

```bash
rg -n "<FieldLabel(?![^>]*htmlFor)|<Label|from \"@/components/ui/label\"|<button|<input|<select|<textarea|<table|<thead|<tbody|<label" apps/web/src/features/data 'apps/web/src/app/(main)/data' --pcre2 --glob '!**/*.test.tsx' --glob '!**/components/ui/**'
rg -n "space-y-|space-x-|animate-pulse|<hr" apps/web/src/features/data 'apps/web/src/app/(main)/data' --glob '!**/*.test.tsx'
```

Expected: no output。

- [ ] **Step 5: Run diff check**

```bash
git diff --check
```

Expected: no output。

- [ ] **Step 6: Chrome visual smoke**

按项目指令使用 Chrome 或 Use Computer：

1. 启动前端开发服务。
2. 打开 `/data`。
3. 检查桌面宽度下：
   - 数据项摘要按钮可点击。
   - 左侧队列和右侧详情不重叠。
   - 更多筛选展开后不遮挡列表。
   - 同步数据选择后只出现一个同步表单。
   - 技术详情默认隐藏，点击后展示字段与来源映射。
4. 检查窄屏下：
   - 队列在上、详情在下。
   - 按钮文案不溢出。
   - 表单项稳定换行。

- [ ] **Step 7: Final commit if verification fixes were needed**

如果 Step 1-6 产生修复：

```bash
git add apps/api apps/web
git commit -m "fix(data): 完善数据项工作台验证问题"
```

如果没有修复，不创建空提交。

---

## Self-Review

- Spec coverage: 计划覆盖后端行动摘要、attention 筛选、计数摘要、聚合索引、前端组件拆分、默认需处理队列、更多筛选、单 dataset 同步、质量处理、技术详情下沉和验证。
- Placeholder scan: 本计划没有未决项描述。
- Type consistency: 后端新增字段在 `DataDimensionItemRead` 与前端 `DataDimensionItemRead` 中同名；catalog 计数字段在后端 `DataDimensionCatalogRead` 与前端类型中同名。
- Scope check: 未新增数据库表、未新增数据项 CRUD、未切换 UI 体系，范围与设计文档一致。
