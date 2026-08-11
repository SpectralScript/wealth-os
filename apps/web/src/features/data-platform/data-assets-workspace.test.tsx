import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";
import { formatDataPlatformDateTime } from "@/features/data-platform/data-platform-presenters";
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

describe("标准数据目录与缓存管理", () => {
  it("按数据对象、市场范围和数据主题展示三级分类", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage) });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findByRole("button", { name: /股票.*1/ })).toBeTruthy();
    expect(await screen.findByRole("button", { name: /A 股.*1/ })).toBeTruthy();
    expect(await screen.findByRole("button", { name: /行情数据.*1/ })).toBeTruthy();
    expect(screen.getByText("股票 / A 股 / 行情数据")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "分类说明" }));
    expect(screen.getByText(/第一层选择数据对象/)).toBeTruthy();
    expect(screen.getByText(/实时和历史数据归在同一个数据对象下/)).toBeTruthy();
  });

  it("只提供数据详情、缓存管理和查询与接入", async () => {
    useClient({ listStandardData: vi.fn().mockResolvedValue(standardDataPage) });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findAllByText("A 股日行情")).toHaveLength(2);
    expect(screen.getByRole("button", { name: /数据详情/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /缓存管理/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /查询与接入/ })).toBeTruthy();
    expect(screen.queryByText("运行记录")).toBeNull();
    expect(screen.queryByText("数据质量")).toBeNull();
    expect(screen.queryByText("数据快照")).toBeNull();
    expect(screen.queryByText("数据版本")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /数据详情/ }));
    const detailsDialog = screen.getByRole("dialog");
    expect(within(detailsDialog).getByRole("tab", { name: "内部调用" })).toBeTruthy();
    expect(within(detailsDialog).getByRole("tab", { name: "FastAPI" })).toBeTruthy();
    expect(within(detailsDialog).getByRole("tab", { name: "Python 策略" })).toBeTruthy();
    expect(within(detailsDialog).queryByText(/wealth_quant_data/)).toBeNull();
  });

  it("在模态框中查看、刷新和删除缓存", async () => {
    const listStandardDataCache = vi.fn().mockResolvedValue(cacheOverview);
    const refreshStandardDataCache = vi.fn().mockResolvedValue(cachedRead);
    const deleteStandardDataCache = vi.fn().mockResolvedValue({ deleted_count: 1 });
    useClient({
      deleteExpiredStandardDataCache: vi.fn().mockResolvedValue({ deleted_count: 0 }),
      deleteStandardDataCache,
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      listStandardDataCache,
      refreshStandardDataCache,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /缓存管理/ }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "缓存管理 · A 股日行情" })).toBeTruthy();
    expect(await within(dialog).findByText("000001.SZ")).toBeTruthy();
    expect(within(dialog).getAllByText("1,024 行")).toHaveLength(2);
    expect(
      within(dialog).getByText(
        `有效至 ${formatDataPlatformDateTime(cacheOverview.entries[0].fresh_until)}`,
      ),
    ).toBeTruthy();
    expect(listStandardDataCache).toHaveBeenCalledWith("cn_a_daily_bars", "all", expect.anything());

    fireEvent.click(within(dialog).getByRole("button", { name: "重新获取" }));
    await waitFor(() => expect(refreshStandardDataCache).toHaveBeenCalledWith(
      "cn_a_daily_bars",
      "cache-1",
    ));

    fireEvent.click(within(dialog).getByRole("button", { name: "删除" }));
    const confirmDialog = screen.getAllByRole("dialog").at(-1)!;
    fireEvent.click(within(confirmDialog).getByRole("button", { name: "确认删除" }));
    await waitFor(() => expect(deleteStandardDataCache).toHaveBeenCalledWith(
      "cn_a_daily_bars",
      "cache-1",
    ));
  });

  it("按证券读取标准数据并展示缓存有效期", async () => {
    const readStandardData = vi.fn().mockResolvedValue(cachedRead);
    useClient({
      listStandardData: vi.fn().mockResolvedValue(standardDataPage),
      readStandardData,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("证券代码"), {
      target: { value: "000001.SZ" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "读取标准数据" }));

    expect(await within(dialog).findByText(/命中有效缓存/)).toBeTruthy();
    expect(within(dialog).getByText("000001.SZ")).toBeTruthy();
    expect(readStandardData).toHaveBeenCalledWith(
      "cn_a_daily_bars",
      expect.objectContaining({ object_ids: ["000001.SZ"], refresh: "if_stale" }),
    );
    const payload = readStandardData.mock.calls[0]?.[1];
    expect(new Date(payload.start).getHours()).toBe(0);
    expect(new Date(payload.start).getMinutes()).toBe(0);
    expect(new Date(payload.end).getHours()).toBe(0);
    expect(new Date(payload.end).getMinutes()).toBe(0);

    fireEvent.click(within(dialog).getByRole("button", { name: "查看接入示例" }));
    const examplesDialog = screen.getAllByRole("dialog").at(-1)!;
    expect(within(examplesDialog).getByText("WealthQuant 内部调用")).toBeTruthy();
    expect(within(examplesDialog).getByText("FastAPI")).toBeTruthy();
    expect(within(examplesDialog).getByText("wealthquant Python 策略")).toBeTruthy();
  });

  it("根据字段契约提供枚举多选、日期格式和布尔筛选", async () => {
    const readStandardData = vi.fn().mockResolvedValue({
      ...cachedRead,
      cache_scope: "exchange",
      item_code: "cn_a_trade_calendar",
      object_ids: ["SSE", "SZSE"],
    });
    useClient({
      listStandardData: vi.fn().mockResolvedValue(typedStandardDataPage),
      readStandardData,
    });

    renderWithQuery(<DataAssetsWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    const dialog = screen.getByRole("dialog");

    expect(within(dialog).getAllByText(/YYYY-MM-DD/).length).toBeGreaterThan(0);
    expect(
      within(dialog).getByRole("checkbox", { name: /上海证券交易所/ }).getAttribute("aria-checked"),
    ).toBe("true");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /深圳证券交易所/ }));

    const fieldSelect = within(dialog).getByRole("combobox", { name: "添加筛选字段" });
    fireEvent.pointerDown(fieldSelect, {
      button: 0,
      ctrlKey: false,
      pointerId: 1,
      pointerType: "mouse",
    });
    fireEvent.click(await screen.findByRole("option", { name: "是否开市 · 布尔值" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "添加筛选" }));

    const booleanSelect = within(dialog).getByRole("combobox", { name: /取值/ });
    fireEvent.pointerDown(booleanSelect, {
      button: 0,
      ctrlKey: false,
      pointerId: 2,
      pointerType: "mouse",
    });
    fireEvent.click(await screen.findByRole("option", { name: "否（false）" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "读取标准数据" }));

    await waitFor(() => expect(readStandardData).toHaveBeenCalledWith(
      "cn_a_trade_calendar",
      expect.objectContaining({
        filters: [{ field: "is_open", operator: "eq", values: [false] }],
        object_ids: ["SSE", "SZSE"],
      }),
    ));

    fireEvent.click(within(dialog).getByRole("button", { name: "查看接入示例" }));
    const examplesDialog = screen.getAllByRole("dialog").at(-1)!;
    expect(within(examplesDialog).getAllByText(/values=\(False,\)/)).toHaveLength(2);
    expect(within(examplesDialog).queryByText(/values=\(false,\)/)).toBeNull();
  });

  it("实时标准数据仍按请求直取且不显示缓存管理", async () => {
    const queryLiveStandardData = vi.fn().mockResolvedValue({
      api_name: "stock_zh_a_spot_em",
      connector_code: "akshare",
      fetched_at: "2026-08-01T02:00:00Z",
      item_code: "live_cn_a_quotes",
      row_count: 1,
      rows: [{ ts_code: "000001.SZ", last_price: 12.34 }],
      source_id: "akshare-main",
      truncated: false,
    });
    useClient({
      listStandardData: vi.fn().mockResolvedValue(liveStandardDataPage),
      queryLiveStandardData,
    });

    renderWithQuery(<DataAssetsWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: /查询与接入/ }));
    expect(screen.queryByRole("button", { name: /缓存管理/ })).toBeNull();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("WealthQuant 内部调用")).toBeTruthy();
    expect(within(dialog).getByText("FastAPI")).toBeTruthy();
    expect(within(dialog).getByText("wealthquant Python 策略")).toBeTruthy();
    expect(within(dialog).queryByText("wealth_quant_data")).toBeNull();
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <NotificationProvider>{children}</NotificationProvider>
    </QueryClientProvider>,
  );
}

function useClient(methods: Partial<DataPlatformClient>) {
  mockedUseDataPlatformClient.mockReturnValue({
    client: methods as unknown as DataPlatformClient,
    isAuthenticated: true,
  });
}

const standardDataPage: StandardDataItemPageRead = {
  items: [
    {
      category_path: ["股票", "A 股", "行情数据"],
      code: "cn_a_daily_bars",
      converter_ref: "cn_a_daily_bars_v2",
      description: "提供未复权开盘、最高、最低、收盘、成交量和成交额。",
      fields: [
        {
          description: "带交易所后缀的证券代码。",
          display_name: "证券代码",
          name: "ts_code",
          nullable: false,
          type: "string",
          unit: null,
        },
        {
          description: "行情所属交易日。",
          display_name: "交易日期",
          name: "trade_date",
          nullable: false,
          type: "date",
          unit: null,
        },
      ],
      fusion_strategy: "TuShare 固定为主值，AKShare 固定用于交叉核对。",
      grain: "每只证券、每个交易日一行。",
      name: "A 股日行情",
      primary_key: ["ts_code", "trade_date"],
      sources: [
        {
          api_name: "daily",
          connector_code: "tushare",
          description: "主行情来源。",
          documentation_url: "https://tushare.pro/document/2?doc_id=27",
          package_name: "TuShare",
          provides_fields: ["open", "close"],
          role: "primary",
        },
      ],
      update_policy: {
        cache_scope: "instrument",
        cadence: "按需更新 · 有效至每个工作日 18:30",
        description: "调用时按证券检查数据库缓存，只有缺失或过期时才更新。",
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
        trigger: "on_request_cached",
      },
    },
  ],
  total: 1,
};

const liveStandardDataPage: StandardDataItemPageRead = {
  items: [
    {
      ...standardDataPage.items[0],
      category_path: ["股票", "A 股", "行情数据"],
      code: "live_cn_a_quotes",
      name: "A 股实时行情",
      update_policy: {
        cache_scope: null,
        cadence: "每次调用实时获取",
        description: "每次调用外部来源且不落库。",
        expiration_policy: null,
        object_id_parameter: null,
        requires_object_ids: false,
        storage_mode: "live",
        trigger: "on_request",
      },
    },
  ],
  total: 1,
};

const typedStandardDataPage: StandardDataItemPageRead = {
  items: [
    {
      ...standardDataPage.items[0],
      category_path: ["股票", "A 股", "基础数据"],
      code: "cn_a_trade_calendar",
      fields: [
        {
          allowed_values: [
            { label: "上海证券交易所", value: "SSE" },
            { label: "深圳证券交易所", value: "SZSE" },
            { label: "北京证券交易所", value: "BSE" },
          ],
          description: "交易所代码。",
          display_name: "交易所",
          example: "SSE",
          filter_operators: ["eq", "in"],
          format: "交易所代码",
          name: "exchange",
          nullable: false,
          pattern: null,
          type: "string",
          unit: null,
        },
        {
          allowed_values: [],
          description: "交易日历日期。",
          display_name: "日期",
          example: "2026-07-31",
          filter_operators: ["eq", "in", "gte", "lte"],
          format: "YYYY-MM-DD",
          name: "calendar_date",
          nullable: false,
          pattern: "^\\d{4}-\\d{2}-\\d{2}$",
          type: "date",
          unit: null,
        },
        {
          allowed_values: [],
          description: "该日是否开市。",
          display_name: "是否开市",
          example: true,
          filter_operators: ["eq", "in"],
          format: "boolean",
          name: "is_open",
          nullable: false,
          pattern: null,
          type: "boolean",
          unit: null,
        },
      ],
      grain: "每个交易所、每个自然日一行。",
      name: "A 股交易日历",
      primary_key: ["exchange", "calendar_date"],
      query_time_field: "calendar_date",
      update_policy: {
        ...standardDataPage.items[0].update_policy,
        cache_scope: "exchange",
        object_id_parameter: "exchange",
      },
    },
  ],
  total: 1,
};

const cachedRead = {
  cache_scope: "instrument",
  cache_status: "hit",
  fetched_at: "2026-08-01T02:00:00Z",
  fresh_until: "2026-08-02T02:00:00Z",
  item_code: "cn_a_daily_bars",
  object_ids: ["000001.SZ"],
  row_count: 1,
  rows: [{ ts_code: "000001.SZ", trade_date: "2026-07-31" }],
  truncated: false,
};

const cacheOverview = {
  entries: [
    {
      api_names: ["daily"],
      cache_id: "cache-1",
      connector_code: "tushare",
      converter_ref: "cn_a_daily_bars_v2",
      fetched_at: "2026-08-01T02:00:00Z",
      fresh_until: "2026-08-02T02:00:00Z",
      is_fresh: true,
      item_code: "cn_a_daily_bars",
      range_end: "2026-08-01T00:00:00Z",
      range_start: "2026-07-01T00:00:00Z",
      row_count: 1024,
      scope_identity: "000001.SZ",
      scope_kind: "instrument",
      source_id: "source-1",
    },
  ],
  expired_count: 0,
  fresh_count: 1,
  item_code: "cn_a_daily_bars",
  row_count: 1024,
  total: 1,
};
