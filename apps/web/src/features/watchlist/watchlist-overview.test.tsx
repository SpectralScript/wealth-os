import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  addWatchlistItem: vi.fn(),
  createWatchlist: vi.fn(),
  deleteWatchlistItem: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
  fetchWatchlists: vi.fn(),
  updateWatchlistItem: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { NotificationProvider } from "@/components/ui/notification";

import { WatchlistOverview } from "./watchlist-overview";

function renderWithNotifications(ui: Parameters<typeof render>[0]) {
  return render(ui, { wrapper: NotificationProvider });
}

const watchlist = {
  id: "watchlist-1",
  name: "核心持仓",
  description: "长期跟踪",
  created_at: "2026-05-15T01:00:00Z",
  updated_at: "2026-05-15T01:00:00Z",
  items: [
    {
      id: "item-1",
      market: "CN",
      symbol: "600000.SS",
      note: "银行样本",
      priority: 1,
      target_price: "12.5000",
      stop_loss_price: "9.5000",
      created_at: "2026-05-15T01:00:00Z",
      updated_at: "2026-05-15T01:00:00Z",
    },
  ],
};

const instrumentProfile = {
  instrument: {
    id: "instrument-1",
    symbol: "600000.SS",
    name: "浦发银行",
    instrument_type: "stock",
    lot_size: 100,
    tick_size: "0.01",
    listing_status: "listed",
    market: {
      id: "market-cn",
      code: "CN",
      name: "China A Share",
      currency: "CNY",
      timezone: "Asia/Shanghai",
    },
    exchange: {
      id: "exchange-sse",
      code: "SSE",
      name: "Shanghai Stock Exchange",
    },
  },
  daily_bars: [],
  data_freshness: {
    latest_trade_date: "2026-05-15",
    latest_provider_code: "csv-fixture",
    expected_latest_trade_date: "2026-05-16",
    status: "stale",
    open_quality_issue_count: 1,
    worst_quality_severity: "warning",
    quality_issue_types: ["STALE_DATA"],
  },
};

describe("自选股概览", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchWatchlists.mockResolvedValue([watchlist]);
    apiMocks.fetchInstrumentProfile.mockResolvedValue(instrumentProfile);
  });

  it("加载自选股列表、条目和画像链接", async () => {
    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchWatchlists).toHaveBeenCalledWith("access-token");
    });

    expect(screen.getByRole("heading", { name: "自选股" })).toBeTruthy();
    expect(screen.getByText("核心持仓")).toBeTruthy();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.getByText("银行样本")).toBeTruthy();
    const profileLink = screen.getByRole("link", { name: "查看画像" }) as HTMLAnchorElement;
    expect(profileLink.getAttribute("href")).toBe("/instruments/CN/600000.SS");
  });

  it("按自选股条目展示日 K 新鲜度摘要", async () => {
    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchInstrumentProfile).toHaveBeenCalledWith(
        "access-token",
        "CN",
        "600000.SS",
      );
    });

    expect(screen.getByText("数据滞后：2026-05-15 / 预期 2026-05-16")).toBeTruthy();
    expect(screen.getByText("1 个开放质量问题")).toBeTruthy();
  });

  it("没有自选股列表时展示空态", async () => {
    apiMocks.fetchWatchlists.mockResolvedValue([]);

    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无自选股列表。")).toBeTruthy();
    });
  });

  it("可以创建新的自选股列表", async () => {
    apiMocks.fetchWatchlists.mockResolvedValue([]);
    apiMocks.createWatchlist.mockResolvedValue({
      id: "watchlist-2",
      name: "事件跟踪",
      description: null,
      created_at: "2026-05-15T02:00:00Z",
      updated_at: "2026-05-15T02:00:00Z",
      items: [],
    });

    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无自选股列表。")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("列表名称"), {
      target: { value: "事件跟踪" },
    });
    fireEvent.click(screen.getByRole("button", { name: "创建列表" }));

    await waitFor(() => {
      expect(apiMocks.createWatchlist).toHaveBeenCalledWith("access-token", {
        name: "事件跟踪",
        description: null,
      });
    });
    expect(screen.getByText("事件跟踪")).toBeTruthy();
  });

  it("可以向自选股列表添加标的", async () => {
    apiMocks.fetchWatchlists.mockResolvedValue([{ ...watchlist, items: [] }]);
    apiMocks.addWatchlistItem.mockResolvedValue({
      id: "item-2",
      market: "HK",
      symbol: "00700.HK",
      note: "互联网样本",
      priority: 2,
      target_price: "430.0000",
      stop_loss_price: null,
      created_at: "2026-05-15T02:00:00Z",
      updated_at: "2026-05-15T02:00:00Z",
    });

    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("核心持仓")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("市场代码"), { target: { value: "HK" } });
    fireEvent.change(screen.getByLabelText("证券代码"), { target: { value: "00700.HK" } });
    fireEvent.change(screen.getByLabelText("备注"), { target: { value: "互联网样本" } });
    fireEvent.change(screen.getByLabelText("优先级"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("目标价"), { target: { value: "430.0000" } });
    fireEvent.click(screen.getByRole("button", { name: "添加标的" }));

    await waitFor(() => {
      expect(apiMocks.addWatchlistItem).toHaveBeenCalledWith("access-token", "watchlist-1", {
        market: "HK",
        symbol: "00700.HK",
        note: "互联网样本",
        priority: 2,
        target_price: "430.0000",
        stop_loss_price: null,
      });
    });
    expect(screen.getByText("HK / 00700.HK")).toBeTruthy();
  });

  it("可以从自选股列表移除标的", async () => {
    apiMocks.deleteWatchlistItem.mockResolvedValue(undefined);

    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "移除 CN / 600000.SS" }));

    await waitFor(() => {
      expect(apiMocks.deleteWatchlistItem).toHaveBeenCalledWith(
        "access-token",
        "watchlist-1",
        "item-1",
      );
    });
    expect(screen.queryByText("CN / 600000.SS")).toBeNull();
  });

  it("可以编辑自选股条目的备注、优先级和价格阈值", async () => {
    apiMocks.updateWatchlistItem.mockResolvedValue({
      ...watchlist.items[0],
      note: "更新后的备注",
      priority: 4,
      target_price: "13.2500",
      stop_loss_price: "9.7500",
    });

    renderWithNotifications(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "编辑 CN / 600000.SS" }));
    fireEvent.change(screen.getByLabelText("编辑备注"), {
      target: { value: "更新后的备注" },
    });
    fireEvent.change(screen.getByLabelText("编辑优先级"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("编辑目标价"), {
      target: { value: "13.2500" },
    });
    fireEvent.change(screen.getByLabelText("编辑止损价"), {
      target: { value: "9.7500" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存 CN / 600000.SS" }));

    await waitFor(() => {
      expect(apiMocks.updateWatchlistItem).toHaveBeenCalledWith(
        "access-token",
        "watchlist-1",
        "item-1",
        {
          note: "更新后的备注",
          priority: 4,
          target_price: "13.2500",
          stop_loss_price: "9.7500",
        },
      );
    });
    expect(screen.getByText("更新后的备注")).toBeTruthy();
    expect(screen.getByText("优先级 4")).toBeTruthy();
    expect(screen.getByText("目标价：13.2500")).toBeTruthy();
  });
});
