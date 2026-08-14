import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { DataPlatformApiError, type DataPlatformClient } from "@/lib/api/data-platform";
import type { StandardDataItemPageRead } from "@/types/data-platform";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/assets",
  useRouter: () => ({ replace }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => {
  replace.mockReset();
});

describe("标准数据目录与正式物化", () => {
  it("展示三级分类、主键和正式存储入口", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage) });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findByRole("button", { name: /股票.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /A 股.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /行情数据.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /分区与存储/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /查询与接入/ })).toBeTruthy();
    expect(screen.getAllByText("按主键幂等写入").length).toBeGreaterThan(0);
  });

  it("只读展示 L2 Parquet 分区和 L1 输入身份", async () => {
    const listStandardDataPartitions = vi.fn().mockResolvedValue(partitionOverview);
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listStandardDataPartitions,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /分区与存储/ }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "分区与存储 · A 股日行情" })).toBeTruthy();
    expect(await within(dialog).findByText("000001.SZ")).toBeTruthy();
    expect(within(dialog).getByText(/业务主键：ts_code \+ trade_date/)).toBeTruthy();
    expect(within(dialog).getByText("1 个来源分区")).toBeTruthy();
    expect(listStandardDataPartitions).toHaveBeenCalledWith(
      "cn_a_daily_bars",
      "all",
      expect.anything(),
    );
    expect(within(dialog).queryByRole("button", { name: /删除|重新获取/ })).toBeNull();
  });

  it("按对象物化并展示本次读取快照", async () => {
    const readStandardData = vi.fn().mockResolvedValue(materializedRead);
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      readStandardData,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("数据对象"), {
      target: { value: "000001.SZ" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "物化并固定本次读取" }));

    expect(await within(dialog).findByText("全部复用已有分区")).toBeTruthy();
    expect(within(dialog).getByText(materializedRead.snapshot_hash)).toBeTruthy();
    expect(within(dialog).getByText("1 → 1 → 1 行")).toBeTruthy();
    await waitFor(() =>
      expect(readStandardData).toHaveBeenCalledWith(
        "cn_a_daily_bars",
        expect.objectContaining({
          object_ids: ["000001.SZ"],
          refresh: "if_missing_or_stale",
        }),
      ),
    );
  });

  it.each([
    {
      emptyReason: "materialized_partitions_empty" as const,
      partitionRows: 0,
      rangeRows: 0,
      title: "已完成物化，但分区内没有标准数据",
      detail: /核对数据对象、日期范围及来源接口覆盖/,
    },
    {
      emptyReason: "no_rows_in_range" as const,
      partitionRows: 4,
      rangeRows: 0,
      title: "分区有数据，但当前时间范围没有匹配记录",
      detail: /有效区间类数据会按区间重叠关系自动匹配/,
    },
    {
      emptyReason: "filters_excluded_all" as const,
      partitionRows: 4,
      rangeRows: 1,
      title: "筛选条件排除了全部记录",
      detail: /修改或清除筛选条件后重试/,
    },
  ])("区分空结果原因：$emptyReason", async ({ emptyReason, partitionRows, rangeRows, title, detail }) => {
    const readStandardData = vi.fn().mockResolvedValue({
      ...materializedRead,
      empty_reason: emptyReason,
      matched_row_count: 0,
      partition_row_count: partitionRows,
      range_row_count: rangeRows,
      row_count: 0,
      rows: [],
    });
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      readStandardData,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("数据对象"), {
      target: { value: "000001.SZ" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "物化并固定本次读取" }));

    expect(await within(dialog).findByText(title)).toBeTruthy();
    expect(within(dialog).getByText(detail)).toBeTruthy();
    expect(within(dialog).getByText(`${partitionRows} → ${rangeRows} → 0 行`)).toBeTruthy();
  });

  it("固定来源禁用且需要新拉取时展示明确错误", async () => {
    const readStandardData = vi.fn().mockRejectedValue(
      new DataPlatformApiError({
        category: "configuration",
        code: "source_disabled",
        diagnostics: {
          connector_code: "tushare",
          item_code: "cn_a_daily_bars",
          stage: "source_disabled",
        },
        message:
          "A 股日行情的固定数据源 tushare 已禁用，无法拉取新的 L1 数据。已存储的标准数据仍可读取；需要补齐或刷新时请先启用该数据源。",
        retryable: false,
        status: 409,
        suggestion: "如需补齐或刷新数据，请先启用固定数据源；已有标准数据仍可直接读取。",
        title: "固定数据源已禁用",
      }),
    );
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      readStandardData,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("数据对象"), {
      target: { value: "000001.SZ" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "物化并固定本次读取" }));

    expect(await within(dialog).findByText("固定数据源已禁用")).toBeTruthy();
    expect(within(dialog).getByText(/已存储的标准数据仍可读取/)).toBeTruthy();
    expect(within(dialog).getByText("source_disabled")).toBeTruthy();
  });

  it("实时数据不显示持久化分区入口", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(liveStandardDataPage) });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findAllByText("A 股实时行情")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: /分区与存储/ })).toBeNull();
    expect(screen.getByRole("button", { name: /查询与接入/ })).toBeTruthy();
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <NotificationProvider>{children}</NotificationProvider>
    </QueryClientProvider>,
  );
}

function useClient(methods: Partial<DataPlatformClient>) {
  mockedUseDataPlatformClient.mockReturnValue({
    client: methods as DataPlatformClient,
    isAuthenticated: true,
  });
}

const standardDataPage: StandardDataItemPageRead = {
  items: [
    {
      category_path: ["股票", "A 股", "行情数据"],
      code: "cn_a_daily_bars",
      converter_ref: "cn_a_daily_bars_v2",
      description: "提供 A 股日行情。",
      fields: [
        {
          allowed_values: [],
          description: "证券代码。",
          display_name: "证券代码",
          example: "000001.SZ",
          filter_operators: ["eq", "in"],
          format: "证券代码.交易所后缀",
          name: "ts_code",
          nullable: false,
          pattern: null,
          type: "string",
          unit: null,
        },
        {
          allowed_values: [],
          description: "交易日期。",
          display_name: "交易日期",
          example: "2026-07-31",
          filter_operators: ["eq", "in", "gte", "lte"],
          format: "YYYY-MM-DD",
          name: "trade_date",
          nullable: false,
          pattern: null,
          type: "date",
          unit: null,
        },
      ],
      fusion_strategy: "单一固定来源。",
      grain: "每只证券、每个交易日一行。",
      name: "A 股日行情",
      primary_key: ["ts_code", "trade_date"],
      query_time_field: "trade_date",
      sources: [
        {
          api_name: "daily",
          connector_code: "tushare",
          description: "固定行情来源。",
          documentation_url: "https://tushare.pro/document/2?doc_id=27",
          package_name: "TuShare",
          provides_fields: ["ts_code", "trade_date"],
          role: "primary",
        },
      ],
      storage_strategy: {
        coverage_mode: "partition",
        duplicate_detection: "按主键幂等写入",
        entity_key_fields: ["ts_code"],
        l1_request_scope: "entity_range",
        load_mode: "append_partition",
        logical_partition_fields: ["ts_code", "month"],
        logical_partition_rule: "证券代码 + 完整自然月",
        lookup_index_fields: ["ts_code", "trade_date"],
        missing_range_rule: "缺失分区整块请求 L1",
        partition_granularity: "month",
        partition_timezone: "Asia/Shanghai",
        physical_partition_fields: ["month"],
        physical_partition_rule: "Parquet 按自然月分区",
        primary_key_fields: ["ts_code", "trade_date"],
        shape: "append_timeseries",
        time_field: "trade_date",
        write_mode: "upsert_by_primary_key",
      },
      update_policy: {
        cadence: "按需物化",
        description: "检查 L2，缺失时请求 L1。",
        expiration_policy: {
          cutoff_time: "18:30",
          day_of_month: null,
          duration_seconds: null,
          mode: "daily_cutoff",
          timezone: "Asia/Shanghai",
          weekdays: [1, 2, 3, 4, 5],
        },
        object_id_parameter: "ts_code",
        requires_object_ids: true,
        storage_mode: "persisted",
        storage_scope: "instrument",
        trigger: "on_request_materialized",
      },
    },
  ],
  total: 1,
};

const liveStandardDataPage: StandardDataItemPageRead = {
  items: [
    {
      ...standardDataPage.items[0],
      code: "live_cn_a_quotes",
      name: "A 股实时行情",
      storage_strategy: null,
      update_policy: {
        cadence: "每次调用",
        description: "实时直取且不落库。",
        expiration_policy: null,
        object_id_parameter: null,
        requires_object_ids: false,
        storage_mode: "live",
        storage_scope: null,
        trigger: "on_request",
      },
    },
  ],
  total: 1,
};

const partitionOverview = {
  entries: [
    {
      byte_size: 4096,
      converter_ref: "cn_a_daily_bars_v2",
      fresh_until: "2026-08-15T10:30:00Z",
      input_hash: `sha256:${"2".repeat(64)}`,
      item_code: "cn_a_daily_bars",
      materialized_at: "2026-08-14T10:00:00Z",
      object_hash: `sha256:${"3".repeat(64)}`,
      object_uri: "https://data.test/canonical/l2/daily.parquet",
      partition_id: "00000000-0000-4000-8000-000000000002",
      partition_key: "month=2026-07",
      primary_key: ["ts_code", "trade_date"],
      range_end: "2026-08-01T00:00:00Z",
      range_start: "2026-07-01T00:00:00Z",
      row_count: 1024,
      scope_identity: "000001.SZ",
      scope_kind: "instrument",
      source_partition_ids: ["00000000-0000-4000-8000-000000000001"],
    },
  ],
  fresh_count: 1,
  item_code: "cn_a_daily_bars",
  row_count: 1024,
  stale_count: 0,
  total: 1,
};

const materializedRead = {
  fresh_until: "2026-08-15T10:30:00Z",
  item_code: "cn_a_daily_bars",
  materialization_status: "reused" as const,
  materialized_at: "2026-08-14T10:00:00Z",
  object_ids: ["000001.SZ"],
  partition_ids: ["00000000-0000-4000-8000-000000000002"],
  partition_row_count: 1,
  range_row_count: 1,
  matched_row_count: 1,
  empty_reason: null,
  row_count: 1,
  rows: [{ trade_date: "2026-07-31", ts_code: "000001.SZ" }],
  snapshot_hash: `sha256:${"4".repeat(64)}`,
  snapshot_id: "00000000-0000-4000-8000-000000000003",
  storage_scope: "instrument" as const,
  truncated: false,
};
