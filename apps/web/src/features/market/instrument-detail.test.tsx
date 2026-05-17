import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchInstrument: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
  fetchNewsArticles: vi.fn(),
  fetchSignals: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href: string;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { InstrumentDetail } from "./instrument-detail";

const instrument = {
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
};

const staleDataFreshness = {
  latest_trade_date: "2026-05-15",
  latest_provider_code: "csv-fixture",
  expected_latest_trade_date: "2026-05-16",
  status: "stale",
  open_quality_issue_count: 1,
  worst_quality_severity: "warning",
  quality_issue_types: ["STALE_DATA"],
};

describe("证券详情", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchInstrument.mockResolvedValue(instrument);
    apiMocks.fetchInstrumentProfile.mockResolvedValue({
      instrument,
      data_freshness: staleDataFreshness,
      daily_bars: [
        {
          id: "bar-1",
          market: "CN",
          symbol: "600000.SS",
          trade_date: "2026-05-15",
          open: "10.5000",
          high: "11.3000",
          low: "10.4000",
          close: "11.2000",
          volume: 12345,
          amount: "138264.0000",
        },
      ],
    });
    apiMocks.fetchNewsArticles.mockResolvedValue([
      {
        id: "article-1",
        title: "浦发银行发布年度报告",
        summary: "年度报告显示资产质量保持稳定。",
        published_at: "2026-05-15T09:30:00Z",
        canonical_url: "https://example.test/notices/001",
        content_hash: "hash-notice-001",
        event_type: "earnings",
        importance: 4,
        source: {
          id: "source-1",
          code: "exchange_notice",
          name: "exchange_notice",
          source_type: "csv",
        },
        source_document: {
          id: "document-1",
          external_id: "notice-001",
          title: "浦发银行发布年度报告",
          published_at: "2026-05-15T09:30:00Z",
          canonical_url: "https://example.test/notices/001",
          content_hash: "hash-notice-001",
          document_url: "https://example.test/notices/001.pdf",
        },
        instrument_links: [{ market: "CN", symbol: "600000.SS" }],
      },
    ]);
    apiMocks.fetchSignals.mockResolvedValue([
      {
        id: "signal-1",
        strategy_version_id: "version-1",
        strategy_run_id: "run-1",
        strategy_code: "simple_momentum",
        strategy_version: "v1",
        market: "CN",
        symbol: "600000.SS",
        signal_date: "2026-05-15",
        signal_type: "strategy_signal",
        direction: "buy",
        confidence: "1.0000",
        status: "active",
        reason: "最近 3 个交易日收盘价涨幅超过 0.0300。",
        expires_at: "2026-05-20T15:00:00Z",
        details: { change_pct: "0.0500" },
        created_at: "2026-05-15T09:30:00Z",
      },
    ]);
  });

  it("通过 profile API 展示最近日 K", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(apiMocks.fetchInstrumentProfile).toHaveBeenCalledWith(
        "access-token",
        "CN",
        "600000.SS",
      );
    });

    expect(screen.getByRole("heading", { name: "最近日 K" })).toBeTruthy();
    expect(screen.getAllByText("2026-05-15").length).toBeGreaterThan(0);
    expect(screen.getByText("收盘价：11.2000")).toBeTruthy();
    expect(screen.getByText("成交量：12345")).toBeTruthy();
  });

  it("展示日 K 数据新鲜度和质量问题摘要", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "数据新鲜度" })).toBeTruthy();
    });

    expect(screen.getByText("状态：滞后")).toBeTruthy();
    expect(screen.getByText("最新交易日：2026-05-15")).toBeTruthy();
    expect(screen.getByText("预期交易日：2026-05-16")).toBeTruthy();
    expect(screen.getByText("数据源：csv-fixture")).toBeTruthy();
    expect(screen.getByText("1 个开放质量问题")).toBeTruthy();
    expect(screen.getByText("STALE_DATA")).toBeTruthy();
  });

  it("没有日 K 时展示空态", async () => {
    apiMocks.fetchInstrumentProfile.mockResolvedValue({
      instrument,
      data_freshness: {
        ...staleDataFreshness,
        latest_trade_date: null,
        latest_provider_code: null,
        status: "missing",
        open_quality_issue_count: 0,
        worst_quality_severity: null,
        quality_issue_types: [],
      },
      daily_bars: [],
    });

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByText("暂无日 K 数据。")).toBeTruthy();
    });
  });

  it("展示关联新闻公告摘要", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(apiMocks.fetchNewsArticles).toHaveBeenCalledWith("access-token", {
        market: "CN",
        symbol: "600000.SS",
        limit: 5,
      });
    });

    expect(screen.getByRole("heading", { name: "关联新闻公告" })).toBeTruthy();
    expect(screen.getByText("浦发银行发布年度报告")).toBeTruthy();
    expect(screen.getByText("年度报告显示资产质量保持稳定。")).toBeTruthy();
    expect(screen.getByText("earnings")).toBeTruthy();
  });

  it("没有关联新闻公告时展示空态", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByText("暂无关联新闻公告。")).toBeTruthy();
    });
  });

  it("调用信号 API 并展示最近策略信号", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(apiMocks.fetchSignals).toHaveBeenCalledWith("access-token", {
        market: "CN",
        symbol: "600000.SS",
        limit: 5,
      });
    });

    expect(screen.getByRole("heading", { name: "策略信号" })).toBeTruthy();
    expect(screen.getByText("simple_momentum")).toBeTruthy();
    expect(screen.getByText("买入")).toBeTruthy();
    expect(screen.getByText("最近 3 个交易日收盘价涨幅超过 0.0300。")).toBeTruthy();
  });

  it("没有策略信号时展示空态", async () => {
    apiMocks.fetchSignals.mockResolvedValue([]);

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByText("暂无策略信号。")).toBeTruthy();
    });
  });
});
