import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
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

describe("WatchlistOverview", () => {
  beforeEach(() => {
    apiMocks.fetchWatchlists.mockResolvedValue([watchlist]);
  });

  it("loads watchlists, items, and profile links", async () => {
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

  it("shows an empty state when there are no watchlists", async () => {
    apiMocks.fetchWatchlists.mockResolvedValue([]);

    render(<WatchlistOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无自选股列表。")).toBeTruthy();
    });
  });
});
