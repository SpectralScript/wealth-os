import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  addWatchlistItem: vi.fn(),
  createWatchlist: vi.fn(),
  deleteWatchlistItem: vi.fn(),
  fetchWatchlists: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { WatchlistOverview } from "./watchlist-overview";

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

describe("自选股概览", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchWatchlists.mockResolvedValue([watchlist]);
  });

  it("加载自选股列表、条目和画像链接", async () => {
    render(<WatchlistOverview accessToken="access-token" />);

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

  it("没有自选股列表时展示空态", async () => {
    apiMocks.fetchWatchlists.mockResolvedValue([]);

    render(<WatchlistOverview accessToken="access-token" />);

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

    render(<WatchlistOverview accessToken="access-token" />);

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

    render(<WatchlistOverview accessToken="access-token" />);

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

    render(<WatchlistOverview accessToken="access-token" />);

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
});
