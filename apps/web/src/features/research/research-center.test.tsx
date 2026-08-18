import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const marketApiMocks = vi.hoisted(() => ({
  fetchInstrumentProfile: vi.fn(),
  fetchMarketCalendar: vi.fn(),
  fetchMarketRules: vi.fn(),
  fetchMarketSessions: vi.fn(),
}));
const researchApiMocks = vi.hoisted(() => ({
  fetchNewsArticles: vi.fn(),
  fetchResearchDataContext: vi.fn(),
  fetchResearchOverview: vi.fn(),
}));

vi.mock("@/lib/api/market", () => marketApiMocks);
vi.mock("@/lib/api/research", () => researchApiMocks);

import { ResearchCenter } from "./research-center";

const market = {
  id: "market-cn",
  code: "CN",
  name: "中国 A 股",
  country_code: "CN",
  currency: "CNY",
  timezone: "Asia/Shanghai",
  exchanges: [{ id: "exchange-sse", code: "SSE", name: "上海证券交易所" }],
};

const instrument = {
  id: "instrument-1",
  symbol: "600000.SS",
  name: "浦发银行",
  instrument_type: "stock",
  lot_size: 100,
  tick_size: "0.01",
  listing_status: "listed",
  listed_on: null,
  delisted_on: null,
  market,
  exchange: market.exchanges[0],
};

const overview = {
  projection_version: "v2",
  cache_key: "research-v2",
  as_of: "2026-08-18T09:00:00+08:00",
  markets: [market],
  instruments: {
    items: [instrument],
    total: 1,
    limit: 8,
    offset: 0,
    has_next: false,
  },
  watchlists: [
    {
      id: "watchlist-1",
      name: "核心观察",
      description: null,
      items: [],
      created_at: "2026-08-18T08:00:00Z",
      updated_at: "2026-08-18T08:00:00Z",
    },
  ],
  news_articles: [],
  findings: [],
};

describe("ResearchCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    researchApiMocks.fetchResearchOverview.mockResolvedValue(overview);
    researchApiMocks.fetchNewsArticles.mockResolvedValue([]);
  });

  it("未登录时不读取研究数据", () => {
    render(<ResearchCenter accessToken={null} />);

    expect(screen.getByText("请先登录后查看研究。")).toBeTruthy();
    expect(researchApiMocks.fetchResearchOverview).not.toHaveBeenCalled();
  });

  it("研究概览只展示平台研究上下文，不恢复旧策略 ORM", async () => {
    render(<ResearchCenter accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "研究概览" })).toBeTruthy();
    });
    expect(screen.getByText("WealthQuant 已剥离")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "研究动作" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "暂无待处理研究线索" })).toBeTruthy();
  });

  it("旧信号与策略工作区明确跳转到 WealthQuant 权威入口", async () => {
    render(<ResearchCenter accessToken="access-token" workspace="strategy-validation" />);

    await waitFor(() => {
      expect(screen.getByText(/历史策略、信号、研究运行与回测 ORM 已物理退役/)).toBeTruthy();
    });
    expect(screen.getByRole("link", { name: "进入实验与回测" }).getAttribute("href")).toBe(
      "/quant/experiments",
    );
  });
});
