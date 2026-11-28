import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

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

beforeAll(async () => {
  await import("./standard-data-item-management");
});

beforeEach(() => {
  replace.mockReset();
});

describe("固定数据版本浏览", () => {
  it("未准入产品的准备深链只展示限制与浏览入口", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue({ ...standardDataPage, items: [{ ...standardDataPage.items[0], code: "cn_a_instruments", name: "A 股证券基本信息" }] }) });
    renderWithQuery(<DataAssetsWorkspace initialFeature="prepare" initialItemCode="cn_a_instruments" />);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("该产品尚未接入数据准备")).toBeTruthy();
    expect(screen.getByRole("button", { name: "查看已有固定版本" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "提交数据准备" })).toBeNull();
  });
  it("保留三级分类并提供固定版本入口", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage) });
    renderWithQuery(<DataAssetsWorkspace />);
    expect(await screen.findByRole("button", { name: /股票.*1/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /固定数据版本/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /查询预览/ })).toBeTruthy();
  });

  it("窄屏选择数据后将焦点移至详情，返回时回到目录", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage) });
    renderWithQuery(<DataAssetsWorkspace />);
    const catalog = await screen.findByRole("region", { name: "标准数据列表" });
    const item = within(catalog).getByRole("button", { name: /cn_a_daily_bars/ });
    fireEvent.click(item);
    const detail = screen.getByRole("region", { name: "标准数据详情" });
    await waitFor(() => expect(document.activeElement).toBe(detail));

    fireEvent.click(within(detail).getByRole("button", { name: "返回数据目录" }));
    await waitFor(() => expect(document.activeElement).toBe(catalog));
  });

  it("展示明确版本、未知单位、缺失与零，并消费签名游标翻页", async () => {
    const previewFixedDataVersion = vi.fn()
      .mockResolvedValueOnce({ version_id: versionId, query_hash: "sha256:query", columns: ["close", "volume"],
        rows: [{ close: null, volume: 0 }], total_rows: 2, offset: 0, next_cursor: "signed-cursor", scanned_rows: 3, scanned_partitions: 1, source_identity: "sha256:source" })
      .mockResolvedValueOnce({ version_id: versionId, query_hash: "sha256:query", columns: ["close", "volume"],
        rows: [{ close: 42.5, volume: 101 }], total_rows: 2, offset: 1, next_cursor: null, scanned_rows: 3, scanned_partitions: 1, source_identity: "sha256:source" });
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listFixedDataVersions: vi.fn().mockResolvedValue({ items: [reference], next_cursor: null }),
      getFixedDataVersion: vi.fn().mockResolvedValue(detail), previewFixedDataVersion });
    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /固定数据版本/ }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("heading", { name: "版本详情 · 合成样本" })).toBeTruthy();
    expect(within(dialog).getAllByText("未声明").length).toBeGreaterThan(0);
    expect(within(dialog).getByText("完整历史")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "查询固定版本" }));
    expect(await within(dialog).findByText("缺失")).toBeTruthy();
    expect(within(dialog).getByRole("cell", { name: /^0$/ })).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "下一页数据" }));
    expect(await within(dialog).findByRole("cell", { name: "42.5" })).toBeTruthy();
    expect(previewFixedDataVersion).toHaveBeenLastCalledWith("ref-1", expect.objectContaining({ cursor: "signed-cursor" }), expect.anything());
    expect(within(dialog).queryByRole("button", { name: /物化|采集|删除/ })).toBeNull();
  });

  it("可见版本为空时不访问旧 Snapshot 路径", async () => {
    const old = vi.fn();
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listFixedDataVersions: vi.fn().mockResolvedValue({ items: [], next_cursor: null }), listQuantDataSnapshots: old });
    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询预览/ }));
    expect(await screen.findByText("暂无可见固定版本")).toBeTruthy();
    expect(old).not.toHaveBeenCalled();
  });

  it("关闭返回原按钮，切换账号作用域后不复用私有版本缓存", async () => {
    const methods = { listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listFixedDataVersions: vi.fn().mockResolvedValue({ items: [{ ...reference, label: "本人私有样本", shared: false }], next_cursor: null }),
      getFixedDataVersion: vi.fn().mockResolvedValue({ ...detail, reference: { ...reference, label: "本人私有样本", shared: false } }) };
    useClient(methods, "user-a:admin");
    renderWithQuery(<DataAssetsWorkspace />);
    const trigger = await screen.findByRole("button", { name: /固定数据版本/ });
    fireEvent.click(trigger);
    expect(await screen.findByRole("heading", { name: "版本详情 · 本人私有样本" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^关闭$/ }));
    await waitFor(() => expect(document.activeElement).toBe(trigger));
    useClient({ ...methods, listFixedDataVersions: vi.fn().mockResolvedValue({ items: [], next_cursor: null }) }, "user-b:viewer");
    fireEvent.click(trigger);
    expect(await screen.findByText("暂无可见固定版本")).toBeTruthy();
    expect(screen.queryByText("本人私有样本")).toBeNull();
  });

  it("错误可以重试恢复，修改查询后清除旧结果", async () => {
    const previewFixedDataVersion = vi.fn().mockRejectedValueOnce(new Error("有界查询未完成"))
      .mockResolvedValueOnce({ version_id: versionId, query_hash: "sha256:query", columns: ["close"], rows: [], total_rows: 0, offset: 0, next_cursor: null, scanned_rows: 0, scanned_partitions: 0, source_identity: "sha256:source" });
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listFixedDataVersions: vi.fn().mockResolvedValue({ items: [reference], next_cursor: null }),
      getFixedDataVersion: vi.fn().mockResolvedValue(detail), previewFixedDataVersion });
    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询预览/ }));
    fireEvent.click(await screen.findByRole("button", { name: "查询固定版本" }));
    expect(await screen.findByText("有界查询未完成")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /重试/ }));
    expect(await screen.findByText("该范围没有记录")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("证券筛选"), { target: { value: "000001.SZ" } });
    expect(screen.queryByText("该范围没有记录")).toBeNull();
  });
});

const versionId = `sha256:${"1".repeat(64)}`;
const reference = { id: "ref-1", item_code: "cn_a_daily_bars", version_id: versionId, label: "合成样本", shared: true, registered_at: "2026-10-24T00:00:00Z" };
const detail = { reference, version_id: versionId, data_name: "os_fixture_daily_prices", kind: "standard", schema_hash: "sha256:spec", history_mode: "complete", fields: [
  { name: "symbol", type: "string", unit: null, nullable: false },
  { name: "trade_date", type: "date32[day]", unit: null, nullable: false },
  { name: "close", type: "double", unit: "CNY/share", nullable: true },
  { name: "volume", type: "int64", unit: null, nullable: true },
], primary_key: ["symbol", "trade_date"], business_time_fields: ["trade_date"], known_at_field: "known_at", business_time_start: "2026-10-01", business_time_end: "2026-10-13", physical_rows: 25, partition_count: 1, encoded_bytes: 2272, upstream_versions: ["sha256:raw"], source_names: ["synthetic_local_fixture"], recipe_hash: "sha256:recipe", source_identity: "sha256:source" };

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

function useClient(methods: Partial<DataPlatformClient>, cacheScope = "test-user:viewer") {
  mockedUseDataPlatformClient.mockReturnValue({
    client: methods as DataPlatformClient,
    isAuthenticated: true,
    cacheScope,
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
