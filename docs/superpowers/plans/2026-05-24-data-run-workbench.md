# 同步与运行记录运行工作台 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将“同步与运行记录”落地为可筛选、可查看详情、可重试失败任务的真实运行工作台。

**Architecture:** 后端新增 `GET /api/v1/data/jobs/workbench`，在不改变 `data_jobs` 表结构的前提下返回分页任务、过滤后总数和状态摘要。前端保留 `DataCenter` 全局快照职责，把运行记录页自己的筛选、分页、选中任务和 workbench 查询状态封装在 `DataRunPanel` 内。

**Tech Stack:** FastAPI、SQLAlchemy、Pydantic、pytest、Next.js、React、TypeScript、Vitest、Testing Library、shadcn-ui 组件体系。

---

## 文件结构

- Modify: `apps/api/app/schemas/datahub.py`
  - 新增 `DataJobSummaryRead` 和 `DataJobWorkbenchRead`。
- Modify: `apps/api/app/api/v1/data.py`
  - 新增 workbench 查询接口和过滤条件 helper。
- Modify: `apps/api/tests/test_datahub_api.py`
  - 增加 workbench 摘要、分页、过滤和搜索测试。
- Modify: `apps/web/src/types/datahub.ts`
  - 新增前端 workbench 类型。
- Modify: `apps/web/src/lib/api-client.ts`
  - 新增 `fetchDataJobWorkbench`。
- Modify: `apps/web/src/features/data/data-center.tsx`
  - 将 `accessToken`、`retryingJobId`、`onRetryJob` 传给 `DataRunPanel`。
- Replace: `apps/web/src/features/data/data-run-panel.tsx`
  - 从只读表格重构为运行工作台组合组件。
- Modify: `apps/web/src/features/data/data-center.test.tsx`
  - 新增 workbench mock 和核心交互测试。

## Task 1: 后端 Workbench API 测试

**Files:**
- Modify: `apps/api/tests/test_datahub_api.py`

- [ ] **Step 1: 写失败测试：workbench 返回摘要和分页信息**

在 `test_list_data_jobs_and_create_queued_job` 后追加：

```python
def test_list_data_job_workbench_returns_summary_and_total() -> None:
    checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-job-workbench@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)
            db.add_all(
                [
                    DataJob(
                        job_code="manual_failed_cn_daily_bar_sync",
                        provider_code="tushare",
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        symbols=["600000.SH"],
                        job_type="manual_sync",
                        status="failed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 2, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=1,
                        error_message="上游接口返回空结果。",
                        params={"trade_date": "2026-05-16"},
                        lineage={"source": "tushare.daily"},
                    ),
                    DataJob(
                        job_code="manual_queued_cn_fund_nav_sync",
                        provider_code="tushare",
                        dataset="cn_fund_nav",
                        market="CN",
                        symbols=[],
                        job_type="manual_sync",
                        status="queued",
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=0,
                        params={},
                        lineage={"created_by": "user-1"},
                    ),
                    DataJob(
                        job_code="manual_running_cn_trade_calendar_sync",
                        provider_code="akshare",
                        dataset="cn_a_trade_calendar",
                        market="CN_A",
                        symbols=[],
                        job_type="manual_sync",
                        status="running",
                        started_at=datetime(2026, 5, 17, 9, 3, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=0,
                        params={"start": "2026-05-16", "end": "2026-05-17"},
                        lineage={"source": "akshare.calendar"},
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/data/jobs/workbench",
            headers=auth_headers(tokens),
            params={"limit": 2, "offset": 0},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 4
    assert payload["limit"] == 2
    assert payload["offset"] == 0
    assert len(payload["items"]) == 2
    assert payload["summary"] == {
        "running_count": 1,
        "failed_count": 1,
        "queued_count": 1,
        "completed_count": 1,
        "latest_success_at": "2026-05-17T09:01:00Z",
    }
```

- [ ] **Step 2: 运行测试并确认失败**

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py::test_list_data_job_workbench_returns_summary_and_total -q
```

Expected: FAIL，状态码为 404 或 schema 不存在，因为 `/api/v1/data/jobs/workbench` 尚未实现。

- [ ] **Step 3: 写失败测试：过滤和搜索同时影响 items 与 summary**

继续追加：

```python
def test_list_data_job_workbench_applies_filters_and_search() -> None:
    checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-job-workbench-filter@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)
            db.add_all(
                [
                    DataProviderRecord(
                        code="akshare",
                        name="AKShare",
                        provider_type="public",
                        config={},
                        is_active=True,
                    ),
                    DataJob(
                        job_code="manual_failed_cn_daily_bar_sync",
                        provider_code="tushare",
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        symbols=["600000.SH"],
                        job_type="manual_sync",
                        status="failed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 2, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=1,
                        error_message="上游接口返回空结果。",
                        params={"trade_date": "2026-05-16"},
                        lineage={"source": "tushare.daily"},
                    ),
                    DataJob(
                        job_code="manual_failed_cn_trade_calendar_sync",
                        provider_code="akshare",
                        dataset="cn_a_trade_calendar",
                        market="CN_A",
                        symbols=[],
                        job_type="manual_sync",
                        status="failed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 4, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=1,
                        error_message="交易日历接口超时。",
                        params={"start": "2026-05-16", "end": "2026-05-17"},
                        lineage={"source": "akshare.calendar"},
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/data/jobs/workbench",
            headers=auth_headers(tokens),
            params={
                "dataset": "cn_a_daily_bars",
                "provider_code": "tushare",
                "status_filter": "failed",
                "job_type": "manual_sync",
                "search": "空结果",
                "limit": 50,
                "offset": 0,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["summary"]["failed_count"] == 1
    assert payload["summary"]["completed_count"] == 0
    assert payload["items"][0]["job_code"] == "manual_failed_cn_daily_bar_sync"
    assert payload["items"][0]["error_message"] == "上游接口返回空结果。"
```

- [ ] **Step 4: 运行测试并确认失败**

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py::test_list_data_job_workbench_applies_filters_and_search -q
```

Expected: FAIL，原因仍为接口未实现。

## Task 2: 后端 Workbench API 实现

**Files:**
- Modify: `apps/api/app/schemas/datahub.py`
- Modify: `apps/api/app/api/v1/data.py`
- Test: `apps/api/tests/test_datahub_api.py`

- [ ] **Step 1: 新增 response schema**

在 `DataJobRead` 后添加：

```python
class DataJobSummaryRead(BaseModel):
    running_count: int
    failed_count: int
    queued_count: int
    completed_count: int
    latest_success_at: datetime | None


class DataJobWorkbenchRead(BaseModel):
    items: list[DataJobRead]
    total: int
    summary: DataJobSummaryRead
    limit: int
    offset: int
```

- [ ] **Step 2: 接入 schema import 与 SQLAlchemy helper import**

在 `apps/api/app/api/v1/data.py` 中把：

```python
from sqlalchemy import select
```

改为：

```python
from sqlalchemy import func, or_, select
```

在 schema import 列表加入：

```python
    DataJobSummaryRead,
    DataJobWorkbenchRead,
```

- [ ] **Step 3: 实现过滤 helper 和接口**

在 `list_data_jobs` 后、`get_ashare_bootstrap_status` 前加入：

```python
Offset = Annotated[int, Query(ge=0)]
WorkbenchLimit = Annotated[int, Query(ge=1, le=100)]


def build_data_job_workbench_conditions(
    *,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    job_type: str | None,
    search: str | None,
) -> list[object]:
    conditions: list[object] = []
    if provider_code:
        conditions.append(DataJob.provider_code == provider_code)
    if dataset:
        conditions.append(DataJob.dataset == dataset)
    if status_filter:
        conditions.append(DataJob.status == status_filter)
    if job_type:
        conditions.append(DataJob.job_type == job_type)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                DataJob.job_code.ilike(pattern),
                DataJob.dataset.ilike(pattern),
                DataJob.provider_code.ilike(pattern),
                DataJob.error_message.ilike(pattern),
            )
        )
    return conditions


@router.get(
    "/jobs/workbench",
    response_model=DataJobWorkbenchRead,
    summary="查看数据任务运行工作台",
    description="返回可分页任务、过滤后总数和当前过滤范围内的运行摘要。",
)
def list_data_job_workbench(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    job_type: str | None = None,
    search: str | None = None,
    limit: WorkbenchLimit = 50,
    offset: Offset = 0,
) -> DataJobWorkbenchRead:
    conditions = build_data_job_workbench_conditions(
        provider_code=provider_code,
        dataset=dataset,
        status_filter=status_filter,
        job_type=job_type,
        search=search,
    )

    total_statement = select(func.count(DataJob.id))
    items_statement = select(DataJob).order_by(DataJob.created_at.desc()).limit(limit).offset(offset)
    if conditions:
        total_statement = total_statement.where(*conditions)
        items_statement = items_statement.where(*conditions)

    total = db.scalar(total_statement) or 0
    items = list(db.scalars(items_statement))

    def count_status(*statuses: str) -> int:
        statement = select(func.count(DataJob.id)).where(DataJob.status.in_(statuses))
        if conditions:
            statement = statement.where(*conditions)
        return db.scalar(statement) or 0

    latest_success_statement = (
        select(DataJob.finished_at)
        .where(DataJob.status == "completed", DataJob.finished_at.is_not(None))
        .order_by(DataJob.finished_at.desc())
        .limit(1)
    )
    if conditions:
        latest_success_statement = latest_success_statement.where(*conditions)

    return DataJobWorkbenchRead(
        items=[DataJobRead.model_validate(item) for item in items],
        total=total,
        summary=DataJobSummaryRead(
            running_count=count_status("running", "syncing"),
            failed_count=count_status("failed"),
            queued_count=count_status("queued", "pending"),
            completed_count=count_status("completed"),
            latest_success_at=db.scalar(latest_success_statement),
        ),
        limit=limit,
        offset=offset,
    )
```

- [ ] **Step 4: 运行后端 workbench 测试**

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py::test_list_data_job_workbench_returns_summary_and_total apps/api/tests/test_datahub_api.py::test_list_data_job_workbench_applies_filters_and_search -q
```

Expected: PASS。

- [ ] **Step 5: 运行 DataHub API 回归测试**

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py -q
```

Expected: PASS。

## Task 3: 前端 API Client 与类型

**Files:**
- Modify: `apps/web/src/types/datahub.ts`
- Modify: `apps/web/src/lib/api-client.ts`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: 写失败测试：默认加载 workbench API**

在 `apiMocks` 中加入：

```typescript
  fetchDataJobWorkbench: vi.fn(),
```

在 `beforeEach` 中加入：

```typescript
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [job],
      total: 1,
      summary: {
        running_count: 0,
        failed_count: 0,
        queued_count: 0,
        completed_count: 1,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });
```

新增测试：

```typescript
  it("同步与运行记录页面加载运行工作台数据", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledWith("access-token", {
        limit: 50,
        offset: 0,
      });
    });
  });
```

- [ ] **Step 2: 运行测试并确认失败**

Run:

```bash
npm run test --workspace web -- apps/web/src/features/data/data-center.test.tsx -t "同步与运行记录页面加载运行工作台数据"
```

Expected: FAIL，因为 `fetchDataJobWorkbench` 尚未被前端调用。

- [ ] **Step 3: 新增前端类型**

在 `DataJobRead` 后添加：

```typescript
export type DataJobSummaryRead = {
  running_count: number;
  failed_count: number;
  queued_count: number;
  completed_count: number;
  latest_success_at: string | null;
};

export type DataJobWorkbenchRead = {
  items: DataJobRead[];
  total: number;
  summary: DataJobSummaryRead;
  limit: number;
  offset: number;
};
```

- [ ] **Step 4: 新增 API client 函数**

在 `apps/web/src/lib/api-client.ts` 的 datahub 类型 import 中加入 `DataJobWorkbenchRead`，并在 `fetchDataJobs` 后添加：

```typescript
export function fetchDataJobWorkbench(
  accessToken: string | null | undefined,
  filters?: {
    providerCode?: string;
    dataset?: string;
    statusFilter?: string;
    jobType?: string;
    search?: string;
    limit?: number;
    offset?: number;
  },
): Promise<DataJobWorkbenchRead> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.jobType) {
    params.set("job_type", filters.jobType);
  }
  if (filters?.search) {
    params.set("search", filters.search);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset != null) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<DataJobWorkbenchRead>(
    `/api/v1/data/jobs/workbench${query ? `?${query}` : ""}`,
    accessToken,
  );
}
```

- [ ] **Step 5: 运行测试**

Run:

```bash
npm run test --workspace web -- apps/web/src/features/data/data-center.test.tsx -t "同步与运行记录页面加载运行工作台数据"
```

Expected: FAIL，因为 `DataRunPanel` 尚未调用该函数；这是 Task 4 的入口。

## Task 4: 运行工作台 UI 与交互

**Files:**
- Modify: `apps/web/src/features/data/data-center.tsx`
- Replace: `apps/web/src/features/data/data-run-panel.tsx`
- Modify: `apps/web/src/features/data/data-center.test.tsx`

- [ ] **Step 1: 写失败测试：展示摘要、处置队列和详情**

在测试文件中新增：

```typescript
  it("同步与运行记录页面展示运行摘要、处置队列和任务详情", async () => {
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [failedJob, { ...job, status: "queued", id: "job-queued" }, job],
      total: 3,
      summary: {
        running_count: 0,
        failed_count: 1,
        queued_count: 1,
        completed_count: 1,
        latest_success_at: "2026-05-17T09:01:00Z",
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByText("待处置失败")).toBeTruthy();
    });

    expect(screen.getByText("运行中")).toBeTruthy();
    expect(screen.getByText("排队中")).toBeTruthy();
    expect(screen.getByText("最近成功")).toBeTruthy();
    expect(screen.getByText("处置队列")).toBeTruthy();
    expect(screen.getByText("上游接口返回空结果。")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /查看 A 股日 K 数据/ }));

    expect(screen.getByRole("heading", { name: "任务详情" })).toBeTruthy();
    expect(screen.getByText("manual_failed_cn_daily_bar_sync")).toBeTruthy();
    expect(screen.getByText("600000.SH")).toBeTruthy();
    expect(screen.getByText(/trade_date/)).toBeTruthy();
    expect(screen.getByText(/tushare.daily/)).toBeTruthy();
  });
```

- [ ] **Step 2: 写失败测试：筛选调用 workbench API**

新增：

```typescript
  it("运行记录筛选会按条件刷新工作台", async () => {
    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalledWith("access-token", {
        limit: 50,
        offset: 0,
      });
    });

    fireEvent.change(screen.getByRole("textbox", { name: "搜索任务" }), {
      target: { value: "空结果" },
    });
    openSelect("任务状态");
    fireEvent.click(await screen.findByRole("option", { name: "失败" }));

    await waitFor(() => {
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenLastCalledWith("access-token", {
        limit: 50,
        offset: 0,
        search: "空结果",
        statusFilter: "failed",
      });
    });
  });
```

- [ ] **Step 3: 写失败测试：运行记录页可重试失败任务**

新增：

```typescript
  it("运行记录页面可以重试失败任务并刷新工作台", async () => {
    apiMocks.fetchDataJobWorkbench.mockResolvedValue({
      items: [failedJob],
      total: 1,
      summary: {
        running_count: 0,
        failed_count: 1,
        queued_count: 0,
        completed_count: 0,
        latest_success_at: null,
      },
      limit: 50,
      offset: 0,
    });

    renderWithNotifications(<DataCenter accessToken="access-token" workspace="runs" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /查看 A 股日 K 数据/ })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /查看 A 股日 K 数据/ }));
    fireEvent.click(screen.getByRole("button", { name: "重试 A 股日 K 数据" }));

    await waitFor(() => {
      expect(apiMocks.runDataJob).toHaveBeenCalledWith("access-token", {
        job_code: "retry_manual_failed_cn_daily_bar_sync",
        provider_code: "tushare",
        dataset: "cn_a_daily_bars",
        market: "CN_A",
        symbols: ["600000.SH"],
        job_type: "manual_sync",
        execute_now: true,
        params: { trade_date: "2026-05-16" },
      });
      expect(apiMocks.fetchDataJobs).toHaveBeenLastCalledWith("access-token", { limit: 20 });
      expect(apiMocks.fetchDataJobWorkbench).toHaveBeenCalled();
    });
  });
```

- [ ] **Step 4: 运行新前端测试并确认失败**

Run:

```bash
npm run test --workspace web -- apps/web/src/features/data/data-center.test.tsx -t "同步与运行记录页面|运行记录"
```

Expected: FAIL，因为 UI 仍是旧表格。

- [ ] **Step 5: 修改 DataCenter 传参**

把 runs 分支中的：

```tsx
          <DataRunPanel jobs={jobs} isReady={isReady} />
```

改为：

```tsx
          <DataRunPanel
            accessToken={accessToken}
            jobs={jobs}
            isReady={isReady}
            onRetryJob={handleRetryDataJob}
            retryingJobId={retryingJobId}
          />
```

- [ ] **Step 6: 重构 DataRunPanel**

用以下结构替换 `apps/web/src/features/data/data-run-panel.tsx`。实现时保持函数名一致，允许在同文件内放局部组件：

```tsx
import { FormEvent, useEffect, useMemo, useState } from "react";
import { RefreshCw, RotateCcw } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { fetchDataJobWorkbench } from "@/lib/api-client";
import type { DataJobRead, DataJobWorkbenchRead } from "@/types/datahub";

import { datasetLabel, formatDateTime, jobStatusText, jobTypeText } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type RunFilters = {
  search: string;
  dataset: string;
  providerCode: string;
  statusFilter: string;
  jobType: string;
};

type DataRunPanelProps = {
  accessToken: string | null;
  jobs: DataJobRead[];
  isReady: boolean;
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => void;
};

const defaultFilters: RunFilters = {
  search: "",
  dataset: "all",
  providerCode: "all",
  statusFilter: "all",
  jobType: "all",
};

export function DataRunPanel({
  accessToken,
  jobs,
  isReady,
  retryingJobId,
  onRetryJob,
}: DataRunPanelProps) {
  const [filters, setFilters] = useState<RunFilters>(defaultFilters);
  const [workbench, setWorkbench] = useState<DataJobWorkbenchRead | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(jobs[0]?.id ?? null);
  const [isLoadingWorkbench, setIsLoadingWorkbench] = useState(false);
  const [workbenchError, setWorkbenchError] = useState<string | null>(null);
  const visibleJobs = workbench?.items ?? jobs;
  const selectedJob =
    visibleJobs.find((job) => job.id === selectedJobId) ?? visibleJobs[0] ?? null;

  async function loadWorkbench(nextFilters = filters) {
    if (!accessToken) {
      return;
    }
    setIsLoadingWorkbench(true);
    setWorkbenchError(null);
    try {
      const result = await fetchDataJobWorkbench(accessToken, {
        limit: 50,
        offset: 0,
        search: nextFilters.search.trim() || undefined,
        dataset: valueOrUndefined(nextFilters.dataset),
        providerCode: valueOrUndefined(nextFilters.providerCode),
        statusFilter: valueOrUndefined(nextFilters.statusFilter),
        jobType: valueOrUndefined(nextFilters.jobType),
      });
      setWorkbench(result);
      setSelectedJobId((current) =>
        result.items.some((job) => job.id === current) ? current : result.items[0]?.id ?? null,
      );
    } catch (error: unknown) {
      setWorkbenchError(error instanceof Error ? error.message : "运行记录加载失败。");
    } finally {
      setIsLoadingWorkbench(false);
    }
  }

  useEffect(() => {
    void loadWorkbench(defaultFilters);
  }, [accessToken]);

  function handleFilterChange(patch: Partial<RunFilters>) {
    const nextFilters = { ...filters, ...patch };
    setFilters(nextFilters);
    void loadWorkbench(nextFilters);
  }

  function handleSearchSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void loadWorkbench(filters);
  }

  function handleClearFilters() {
    setFilters(defaultFilters);
    void loadWorkbench(defaultFilters);
  }

  async function handleRefresh() {
    await loadWorkbench(filters);
  }

  return (
    <DataSection
      description="查看 DataHub 同步任务的执行状态、来源、参数和写入统计，并对失败任务进行处置。"
      title="运行工作台"
    >
      <div className="flex flex-col gap-5">
        <RunSummaryStrip jobs={visibleJobs} workbench={workbench} />
        <div className="grid gap-4 xl:grid-cols-[280px_minmax(0,1fr)]">
          <RunAttentionQueue
            jobs={visibleJobs}
            onSelectJob={setSelectedJobId}
            selectedJobId={selectedJob?.id ?? null}
          />
          <div className="flex min-w-0 flex-col gap-4">
            <RunJobFilters
              filters={filters}
              jobs={visibleJobs}
              onClearFilters={handleClearFilters}
              onFilterChange={handleFilterChange}
              onRefresh={handleRefresh}
              onSearchSubmit={handleSearchSubmit}
            />
            {workbenchError ? (
              <Alert className="border-danger/25 text-danger">
                <AlertDescription>{workbenchError}</AlertDescription>
              </Alert>
            ) : null}
            {isLoadingWorkbench ? <LoadingState>正在刷新运行记录...</LoadingState> : null}
            <RunJobTable
              jobs={visibleJobs}
              onSelectJob={setSelectedJobId}
              selectedJobId={selectedJob?.id ?? null}
              total={workbench?.total ?? visibleJobs.length}
            />
            {isReady && visibleJobs.length === 0 ? (
              <EmptyState title={hasActiveFilters(filters) ? "没有符合筛选条件的同步记录" : "暂无同步记录"}>
                {hasActiveFilters(filters) ? (
                  <Button onClick={handleClearFilters} size="sm" type="button" variant="outline">
                    清空筛选
                  </Button>
                ) : (
                  "完成一次同步后，这里会展示真实运行记录。"
                )}
              </EmptyState>
            ) : null}
            <RunJobDetail
              job={selectedJob}
              onRetryJob={onRetryJob}
              retryingJobId={retryingJobId}
            />
          </div>
        </div>
      </div>
    </DataSection>
  );
}
```

继续在同文件补齐局部组件和 helper：

```tsx
function RunSummaryStrip({
  jobs,
  workbench,
}: {
  jobs: DataJobRead[];
  workbench: DataJobWorkbenchRead | null;
}) {
  const fallbackSummary = useMemo(
    () => ({
      running_count: jobs.filter((job) => ["running", "syncing"].includes(job.status)).length,
      failed_count: jobs.filter((job) => job.status === "failed").length,
      queued_count: jobs.filter((job) => ["queued", "pending"].includes(job.status)).length,
      completed_count: jobs.filter((job) => job.status === "completed").length,
      latest_success_at:
        jobs
          .filter((job) => job.status === "completed" && job.finished_at)
          .map((job) => job.finished_at)
          .sort()
          .at(-1) ?? null,
    }),
    [jobs],
  );
  const summary = workbench?.summary ?? fallbackSummary;

  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <RunMetric label="运行中" tone={summary.running_count > 0 ? "degraded" : "ok"} value={summary.running_count} />
      <RunMetric label="待处置失败" tone={summary.failed_count > 0 ? "failed" : "ok"} value={summary.failed_count} />
      <RunMetric label="排队中" tone={summary.queued_count > 0 ? "neutral" : "ok"} value={summary.queued_count} />
      <RunMetric
        label="最近成功"
        tone={summary.latest_success_at ? "ok" : "neutral"}
        value={summary.latest_success_at ? formatDateTime(summary.latest_success_at) : "暂无"}
      />
    </div>
  );
}

function RunMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: number | string;
  tone: StatusTone;
}) {
  return (
    <div className="min-h-24 rounded-md border border-border bg-background p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-muted-foreground">{label}</p>
        <StatusPill tone={tone}>{typeof value === "number" ? value : "状态"}</StatusPill>
      </div>
      <p className="mt-3 break-words text-xl font-semibold text-foreground">{value}</p>
    </div>
  );
}
```

```tsx
function RunAttentionQueue({
  jobs,
  selectedJobId,
  onSelectJob,
}: {
  jobs: DataJobRead[];
  selectedJobId: string | null;
  onSelectJob: (jobId: string) => void;
}) {
  const attentionJobs = [...jobs]
    .filter((job) => ["failed", "running", "syncing", "queued", "pending"].includes(job.status))
    .sort((left, right) => attentionPriority(left.status) - attentionPriority(right.status))
    .slice(0, 6);

  return (
    <section className="flex flex-col gap-3 rounded-md border border-border bg-background p-4">
      <div>
        <h4 className="text-sm font-semibold text-foreground">处置队列</h4>
        <p className="mt-1 text-xs leading-5 text-muted-foreground">
          优先查看失败、运行中和排队任务。
        </p>
      </div>
      {attentionJobs.length > 0 ? (
        <div className="flex flex-col gap-2">
          {attentionJobs.map((job) => (
            <Button
              className="h-auto justify-start whitespace-normal px-3 py-2 text-left"
              key={job.id}
              onClick={() => onSelectJob(job.id)}
              type="button"
              variant={selectedJobId === job.id ? "secondary" : "outline"}
            >
              <span className="flex min-w-0 flex-col gap-1">
                <span className="font-medium">{datasetLabel(job.dataset)}</span>
                <span className="text-xs text-muted-foreground">
                  {job.provider_code} · {jobStatusText(job.status)}
                  {job.error_message ? ` · ${job.error_message}` : ""}
                </span>
              </span>
            </Button>
          ))}
        </div>
      ) : (
        <EmptyState title="暂无待处置任务">当前筛选范围内没有失败、运行中或排队任务。</EmptyState>
      )}
    </section>
  );
}
```

```tsx
function RunJobFilters({
  filters,
  jobs,
  onFilterChange,
  onSearchSubmit,
  onRefresh,
  onClearFilters,
}: {
  filters: RunFilters;
  jobs: DataJobRead[];
  onFilterChange: (patch: Partial<RunFilters>) => void;
  onSearchSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onRefresh: () => void;
  onClearFilters: () => void;
}) {
  const datasets = uniqueOptions(jobs.map((job) => job.dataset));
  const providers = uniqueOptions(jobs.map((job) => job.provider_code));
  const jobTypes = uniqueOptions(jobs.map((job) => job.job_type));

  return (
    <form className="rounded-md border border-border bg-background p-4" onSubmit={onSearchSubmit}>
      <FieldGroup className="grid gap-3 lg:grid-cols-[minmax(180px,1.2fr)_repeat(4,minmax(120px,1fr))_auto]">
        <Field>
          <FieldLabel htmlFor="run-search">搜索任务</FieldLabel>
          <Input
            id="run-search"
            onChange={(event) => onFilterChange({ search: event.target.value })}
            placeholder="任务编码、错误、数据源"
            value={filters.search}
          />
        </Field>
        <RunSelect label="同步数据" value={filters.dataset} onValueChange={(value) => onFilterChange({ dataset: value })} options={datasets.map((value) => ({ value, label: datasetLabel(value) }))} />
        <RunSelect label="数据源" value={filters.providerCode} onValueChange={(value) => onFilterChange({ providerCode: value })} options={providers.map((value) => ({ value, label: value }))} />
        <RunSelect
          label="任务状态"
          value={filters.statusFilter}
          onValueChange={(value) => onFilterChange({ statusFilter: value })}
          options={[
            { value: "failed", label: "失败" },
            { value: "running", label: "运行中" },
            { value: "queued", label: "排队中" },
            { value: "completed", label: "已完成" },
          ]}
        />
        <RunSelect label="任务类型" value={filters.jobType} onValueChange={(value) => onFilterChange({ jobType: value })} options={jobTypes.map((value) => ({ value, label: jobTypeText(value) }))} />
        <div className="flex items-end gap-2">
          <Button type="submit" variant="outline">查询</Button>
          <Button onClick={onRefresh} size="icon" type="button" variant="outline" aria-label="刷新运行记录">
            <RefreshCw />
          </Button>
          <Button onClick={onClearFilters} type="button" variant="ghost">清空</Button>
        </div>
      </FieldGroup>
    </form>
  );
}
```

```tsx
function RunSelect({
  label,
  value,
  onValueChange,
  options,
}: {
  label: string;
  value: string;
  onValueChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  const id = `run-filter-${label}`;
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select value={value} onValueChange={onValueChange}>
        <SelectTrigger id={id} aria-label={label}>
          <SelectValue placeholder={`选择${label}`} />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectItem value="all">全部</SelectItem>
            {options.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  );
}
```

```tsx
function RunJobTable({
  jobs,
  total,
  selectedJobId,
  onSelectJob,
}: {
  jobs: DataJobRead[];
  total: number;
  selectedJobId: string | null;
  onSelectJob: (jobId: string) => void;
}) {
  return (
    <div className="overflow-hidden rounded-md border border-border bg-background">
      <div className="border-b border-border px-4 py-3 text-sm text-muted-foreground">
        当前显示 {jobs.length} / {total} 条任务
      </div>
      {jobs.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>同步数据</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>数据源</TableHead>
              <TableHead>任务类型</TableHead>
              <TableHead>耗时</TableHead>
              <TableHead>写入/更新/失败</TableHead>
              <TableHead>操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {jobs.map((job) => (
              <TableRow key={job.id} className={selectedJobId === job.id ? "bg-muted/40" : undefined}>
                <TableCell>{datasetLabel(job.dataset)}</TableCell>
                <TableCell><StatusPill tone={toneForJob(job.status)}>{jobStatusText(job.status)}</StatusPill></TableCell>
                <TableCell>{job.provider_code} · {job.market ?? "默认市场"}</TableCell>
                <TableCell>{jobTypeText(job.job_type)}</TableCell>
                <TableCell>{formatJobDuration(job)}</TableCell>
                <TableCell>{job.records_inserted} / {job.records_updated} / {job.records_failed}</TableCell>
                <TableCell>
                  <Button onClick={() => onSelectJob(job.id)} size="sm" type="button" variant="outline">
                    查看 {datasetLabel(job.dataset)}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
    </div>
  );
}
```

```tsx
function RunJobDetail({
  job,
  retryingJobId,
  onRetryJob,
}: {
  job: DataJobRead | null;
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => void;
}) {
  if (!job) {
    return (
      <div className="rounded-md border border-border bg-background p-4">
        <EmptyState title="选择一条任务查看参数、错误和血缘信息。">
          任务详情会展示真实运行参数和写入线索。
        </EmptyState>
      </div>
    );
  }

  return (
    <section className="rounded-md border border-border bg-background p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h4 className="text-base font-semibold text-foreground">任务详情</h4>
          <p className="mt-1 text-sm text-muted-foreground">{job.job_code}</p>
        </div>
        {job.status === "failed" ? (
          <Button
            disabled={retryingJobId === job.id}
            onClick={() => onRetryJob(job)}
            size="sm"
            type="button"
            variant="outline"
          >
            <RotateCcw />
            重试 {datasetLabel(job.dataset)}
          </Button>
        ) : null}
      </div>
      <dl className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <DetailItem label="同步数据" value={datasetLabel(job.dataset)} />
        <DetailItem label="数据源" value={`${job.provider_code} · ${job.market ?? "默认市场"}`} />
        <DetailItem label="任务类型" value={jobTypeText(job.job_type)} />
        <DetailItem label="开始时间" value={formatDateTime(job.started_at)} />
        <DetailItem label="结束时间" value={formatDateTime(job.finished_at)} />
        <DetailItem label="耗时" value={formatJobDuration(job)} />
        <DetailItem label="证券代码" value={job.symbols.length > 0 ? job.symbols.join("、") : "全部"} />
        <DetailItem label="读取/新增/更新/失败" value={`${job.records_fetched} / ${job.records_inserted} / ${job.records_updated} / ${job.records_failed}`} />
        <DetailItem label="错误信息" value={job.error_message ?? "无"} />
      </dl>
      <div className="mt-4 grid gap-3 lg:grid-cols-2">
        <JsonBlock label="运行参数" value={job.params} />
        <JsonBlock label="血缘信息" value={job.lineage} />
      </div>
    </section>
  );
}
```

```tsx
function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-muted/10 px-3 py-2">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words text-sm font-medium text-foreground">{value}</dd>
    </div>
  );
}

function JsonBlock({ label, value }: { label: string; value: Record<string, unknown> }) {
  return (
    <div className="rounded-md border border-border bg-muted/10 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs leading-5 text-foreground">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  );
}

function valueOrUndefined(value: string) {
  return value === "all" ? undefined : value;
}

function hasActiveFilters(filters: RunFilters) {
  return (
    filters.search.trim() ||
    filters.dataset !== "all" ||
    filters.providerCode !== "all" ||
    filters.statusFilter !== "all" ||
    filters.jobType !== "all"
  );
}

function uniqueOptions(values: string[]) {
  return [...new Set(values.filter(Boolean))].sort((left, right) => left.localeCompare(right));
}

function attentionPriority(status: string) {
  if (status === "failed") {
    return 0;
  }
  if (status === "running" || status === "syncing") {
    return 1;
  }
  return 2;
}

function toneForJob(status: string): StatusTone {
  if (status === "completed") {
    return "ok";
  }
  if (status === "failed") {
    return "failed";
  }
  if (["running", "syncing", "queued", "pending"].includes(status)) {
    return "degraded";
  }
  return "neutral";
}

function formatJobDuration(job: DataJobRead) {
  if (!job.started_at || !job.finished_at) {
    return job.started_at ? "运行中" : "未开始";
  }
  const milliseconds = new Date(job.finished_at).getTime() - new Date(job.started_at).getTime();
  if (!Number.isFinite(milliseconds) || milliseconds < 0) {
    return "未知";
  }
  const seconds = Math.round(milliseconds / 1000);
  if (seconds < 60) {
    return `${seconds} 秒`;
  }
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`;
}
```

- [ ] **Step 7: 运行前端新测试**

Run:

```bash
npm run test --workspace web -- apps/web/src/features/data/data-center.test.tsx -t "同步与运行记录页面|运行记录"
```

Expected: PASS。

## Task 5: 回归、样式扫描和浏览器验证

**Files:**
- Modify only if verification exposes defects.

- [ ] **Step 1: 运行后端回归**

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py -q
```

Expected: PASS。

- [ ] **Step 2: 运行前端测试**

Run:

```bash
npm run test --workspace web -- apps/web/src/features/data/data-center.test.tsx
```

Expected: PASS。

- [ ] **Step 3: 运行 lint 与 typecheck**

Run:

```bash
npm run lint --workspace web
npm run typecheck --workspace web
```

Expected: PASS。

- [ ] **Step 4: 扫描 UI 规范常见偏离**

Run:

```bash
rg -n "<FieldLabel(?![^>]*htmlFor)|<Label|from \"@/components/ui/label\"|<button|<input|<select|<textarea|<table|<thead|<tbody|<label" apps/web/src --pcre2 --glob '!**/*.test.tsx' --glob '!**/components/ui/**'
rg -n "space-y-|space-x-|animate-pulse|<hr" apps/web/src --glob '!**/*.test.tsx'
```

Expected: 新增运行工作台代码不引入这些偏离；如果仓库已有历史结果，确认没有来自 `apps/web/src/features/data/data-run-panel.tsx` 的新增问题。

- [ ] **Step 5: 启动前端并用 Chrome / Use Computer 做图形化验证**

Run:

```bash
npm run dev --workspace web
```

Expected: dev server 输出本地 URL。

用 Chrome 或 Use Computer 打开数据中心的同步与运行记录页，验证：

- 页面不是空白。
- 没有 Next.js 或运行时错误 overlay。
- 桌面宽度下摘要、处置队列、筛选、表格、详情不重叠。
- 移动宽度下内容单列排列，按钮文案不溢出。
- 点击任务行后详情切换。
- 点击失败任务的重试按钮会触发请求或在 mock/开发数据中给出明确错误，不出现无响应状态。

- [ ] **Step 6: 最终检查**

Run:

```bash
git status --short
git diff --stat
```

Expected: 只包含本计划涉及的后端、前端和测试文件。
