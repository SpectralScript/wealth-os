import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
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

describe("标准数据目录与 WealthQuant 事实切换", () => {
  it("展示三级分类、主键和 WealthQuant Snapshot 入口", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage) });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findByRole("button", { name: /股票.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /A 股.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /行情数据.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Snapshot 与分区/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /查询与接入/ })).toBeTruthy();
    expect(screen.getAllByText("按主键幂等写入").length).toBeGreaterThan(0);
  });

  it("只读展示 WealthQuant L2 Snapshot、Parquet 和冻结的 L1 输入", async () => {
    const listQuantDataSnapshots = vi.fn().mockResolvedValue(quantSnapshots);
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listQuantDataSnapshots,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /Snapshot 与分区/ }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Snapshot 与分区 · A 股日行情" })).toBeTruthy();
    expect(await within(dialog).findByText("m6_12_cn_a_daily_bars_v1")).toBeTruthy();
    expect(within(dialog).getByText("month=2026-07")).toBeTruthy();
    expect(within(dialog).getByText("1 个 Snapshot")).toBeTruthy();
    expect(within(dialog).getByText("1 个分区引用")).toBeTruthy();
    expect(listQuantDataSnapshots).toHaveBeenCalledWith("cn_a_daily_bars", expect.anything());
    expect(within(dialog).queryByRole("button", { name: /物化|刷新|删除/ })).toBeNull();
  });

  it("查询与接入只给出 WealthQuant 公共包和有界读取语义", async () => {
    const listQuantDataSnapshots = vi.fn().mockResolvedValue(quantSnapshots);
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listQuantDataSnapshots,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    const dialog = screen.getByRole("dialog");
    expect(await within(dialog).findByText("独立 Python 包")).toBeTruthy();
    expect(within(dialog).getByText("WealthOS 只读 API")).toBeTruthy();
    expect(within(dialog).getByText(/读取必须绑定完整契约和有界分区/)).toBeTruthy();
    expect(within(dialog).queryByRole("button", { name: /物化并固定/ })).toBeNull();
  });

  it("实时数据不显示持久化分区入口", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(liveStandardDataPage) });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findAllByText("A 股实时行情")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: /Snapshot 与分区/ })).toBeNull();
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

const quantSnapshots = [
  {
    as_of: "2026-08-01T00:00:00Z",
    byte_count: 4096,
    created_at: "2026-08-01T00:01:00Z",
    disposition: "canonical",
    identity: {
      asset_key: "cn_a_daily_bars",
      contract_hash: `sha256:${"1".repeat(64)}`,
      contract_version: 1,
      layer: "standard",
      manifest_hash: `sha256:${"2".repeat(64)}`,
      snapshot_id: "m6_12_cn_a_daily_bars_v1",
    },
    input_snapshot_ids: ["m6_12_tushare_daily_l1_v1"],
    partition_count: 1,
    partitions: [
      {
        byte_count: 4096,
        effective_end: "2026-08-01T00:00:00Z",
        effective_start: "2026-07-01T00:00:00Z",
        input_snapshot_ids: ["m6_12_tushare_daily_l1_v1"],
        known_end: "2026-08-01T00:00:00Z",
        known_start: "2026-07-01T00:00:00Z",
        object_hash: `sha256:${"3".repeat(64)}`,
        partition_key: { month: "2026-07" },
        row_count: 1024,
        schema_hash: `sha256:${"4".repeat(64)}`,
      },
    ],
    quality_status: "pass",
    row_count: 1024,
  },
];
