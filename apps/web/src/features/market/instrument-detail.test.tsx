import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";

const apiMocks = vi.hoisted(() => ({
  fetchInstrumentLifecycleEvents: vi.fn(),
  fetchInstrument: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
  fetchNewsArticles: vi.fn(),
  fetchSignals: vi.fn(),
  processInstrumentLifecycleEvents: vi.fn(),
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

vi.mock("@/lib/api/corporate-actions", () => apiMocks);
vi.mock("@/lib/api/market", () => apiMocks);
vi.mock("@/lib/api/research", () => apiMocks);

import { InstrumentDetail } from "./instrument-detail";

const instrument = {
  id: "instrument-1",
  symbol: "600000.SS",
  name: "浦发银行",
  instrument_type: "stock",
  lot_size: 100,
  tick_size: "0.01",
  listing_status: "listed",
  listed_on: "1999-11-10",
  delisted_on: null,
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

describe("标的详情", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchInstrument.mockResolvedValue(instrument);
    apiMocks.fetchInstrumentLifecycleEvents.mockResolvedValue([]);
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
      identifiers: [
        {
          id: "identifier-1",
          instrument_id: "instrument-1",
          identifier_type: "ticker",
          value: "600000.SS",
          provider_code: "tushare",
          valid_from: "1999-11-10",
          valid_to: null,
          known_at: "2026-05-15T09:00:00Z",
          ingested_at: "2026-05-15T09:01:00Z",
          is_primary: true,
          metadata: {},
        },
      ],
      corporate_actions: [
        {
          id: "action-1",
          instrument_id: "instrument-1",
          action_type: "cash_dividend",
          provider_code: "tushare",
          source_event_id: "dividend-2026",
          source_hash: "sha256:action-1",
          ex_date: "2026-06-20",
          record_date: "2026-06-21",
          payable_date: "2026-06-28",
          effective_at: "2026-06-20T00:00:00Z",
          known_at: "2026-05-15T09:00:00Z",
          ingested_at: "2026-05-15T09:01:00Z",
          status: "confirmed",
          terms: { cash_per_share: "0.12" },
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
          evidence_record_id: "data-record-1",
          evidence_data_item_code: "cn_stock_announcements",
          evidence_known_at: "2026-05-15T09:30:00Z",
          evidence_ingested_at: "2026-05-15T09:35:00Z",
          content_excerpt: "年度报告显示资产质量保持稳定。",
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

  it("返回入口指向研究工作台标的池", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    const backLink = await screen.findByRole("link", { name: "返回标的池" });

    expect(backLink.getAttribute("href")).toBe("/research/instrument-pool");
  });

  it("标的不存在时展示带恢复路径的错误状态", async () => {
    apiMocks.fetchInstrumentProfile.mockRejectedValue(new Error("未找到该证券。"));

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    expect(await screen.findByRole("heading", { name: "无法加载标的详情" })).toBeTruthy();
    expect(
      screen.getByText(
        "未找到该证券。请核对市场代码和证券代码；若标的应当存在，再检查主数据同步记录。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "检查标的目录" }).getAttribute("href")).toBe(
      "/research/instrument-pool",
    );
    expect(screen.getByRole("link", { name: "查看数据同步" }).getAttribute("href")).toBe(
      "/data/runs",
    );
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
    expect(screen.getByText("股票")).toBeTruthy();
    expect(screen.getByText("上市")).toBeTruthy();
    expect(screen.queryByText("stock")).toBeNull();
    expect(screen.queryByText("listed")).toBeNull();
    expect(screen.getAllByText("2026-05-15").length).toBeGreaterThan(0);
    expect(screen.getByText("开盘：10.50")).toBeTruthy();
    expect(screen.getByText("收盘价：11.20")).toBeTruthy();
    expect(screen.getByText("成交量：12,345")).toBeTruthy();
    expect(screen.getByText("成交额：138,264.00")).toBeTruthy();
    expect(screen.queryByText("收盘价：11.2000")).toBeNull();
    expect(screen.queryByText("成交量：12345")).toBeNull();
  });

  it("展示永久证券标识、代码有效期和公司行动修订", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    expect(
      await screen.findByRole("heading", { name: "证券身份与代码历史" }),
    ).toBeTruthy();
    expect(screen.getByText("instrument-1")).toBeTruthy();
    expect(screen.getByText("1999-11-10 至 当前")).toBeTruthy();
    expect(screen.getByText("交易代码")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "公司行动" })).toBeTruthy();
    expect(screen.getByText("现金分红")).toBeTruthy();
    expect(screen.getByText("已确认")).toBeTruthy();
    expect(screen.getByText("cash_per_share：0.12")).toBeTruthy();
    expect(screen.getByText("tushare · dividend-2026")).toBeTruthy();
  });

  it("管理员可查看被阻断的代码变更并重试", async () => {
    const lifecycleEvent = {
      id: "application-1",
      corporate_action_id: "action-symbol",
      instrument_id: "instrument-1",
      event_type: "symbol_change",
      effective_date: "2026-07-20",
      status: "blocked",
      input_hash: "a".repeat(64),
      attempt_count: 1,
      last_error: "存在已提交活动订单，必须先等待券商终态回报。",
      evidence: {},
      applied_at: null,
      created_at: "2026-07-20T08:00:00+08:00",
      updated_at: "2026-07-20T08:00:00+08:00",
      corporate_action: {
        id: "action-symbol",
        instrument_id: "instrument-1",
        action_type: "symbol_change",
        provider_code: "official_document_import",
        source_event_id: "symbol-change:fixture",
        source_hash: "a".repeat(64),
        ex_date: "2026-07-20",
        record_date: null,
        payable_date: null,
        effective_at: "2026-07-20T00:00:00+08:00",
        known_at: "2026-07-19T18:00:00+08:00",
        ingested_at: "2026-07-19T18:00:00+08:00",
        status: "confirmed",
        terms: {
          old_symbol: "600000.SS",
          new_symbol: "600001.SS",
        },
      },
    };
    apiMocks.fetchInstrumentLifecycleEvents.mockResolvedValue([
      lifecycleEvent,
    ]);
    apiMocks.processInstrumentLifecycleEvents.mockResolvedValue([
      lifecycleEvent,
    ]);

    render(
      <NotificationProvider>
        <InstrumentDetail
          accessToken="access-token"
          isAdmin
          marketCode="CN"
          symbol="600000.SS"
        />
      </NotificationProvider>,
    );

    expect(await screen.findByText("身份生命周期事件")).toBeTruthy();
    expect(screen.getByText("已阻断")).toBeTruthy();
    expect(screen.getByText("600000.SS → 600001.SS")).toBeTruthy();
    expect(screen.getByText(/存在已提交活动订单/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重试到期事件" }));

    await waitFor(() => {
      expect(
        apiMocks.processInstrumentLifecycleEvents,
      ).toHaveBeenCalledWith("access-token", expect.any(String));
    });
  });

  it("展示行情更新和质量问题摘要", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "行情更新" })).toBeTruthy();
    });

    expect(screen.getByText("状态：滞后")).toBeTruthy();
    expect(screen.getByText("最新交易日：2026-05-15")).toBeTruthy();
    expect(screen.getByText("预期交易日：2026-05-16")).toBeTruthy();
    expect(screen.getByText("行情来源：csv-fixture")).toBeTruthy();
    expect(screen.getByText("1 个开放质量问题")).toBeTruthy();
    expect(screen.getByText("行情滞后")).toBeTruthy();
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
      expect(screen.getByRole("heading", { name: "暂无日 K 数据" })).toBeTruthy();
      expect(
        screen.getByText(
          "暂无日 K 数据。先同步行情数据，确认复权、停牌和成交量完整后，再回到标的画像判断近期趋势。",
        ),
      ).toBeTruthy();
    });
    expect(screen.queryByText("暂无日 K 数据。")).toBeNull();
    expect(screen.getByRole("link", { name: "同步行情数据" }).getAttribute("href")).toBe(
      "/data/runs",
    );
    expect(screen.getByRole("link", { name: "查看标的池" }).getAttribute("href")).toBe(
      "/research/instrument-pool",
    );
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
    expect(screen.getByText("业绩公告")).toBeTruthy();
    expect(screen.getByText("DataHub 证据")).toBeTruthy();
    expect(screen.getByText("仅外部原文")).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看原文" }).getAttribute("href")).toBe(
      "https://example.test/notices/001.pdf",
    );
    expect(screen.queryByText("earnings")).toBeNull();
  });

  it("没有关联新闻公告时展示空态", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无关联新闻公告" })).toBeTruthy();
      expect(
        screen.getByText(
          "暂无关联新闻公告。先同步公告和新闻，再到事件监测核对是否有业绩、监管或行业催化。",
        ),
      ).toBeTruthy();
    });
    expect(screen.queryByText("暂无关联新闻公告。")).toBeNull();
    expect(screen.getByRole("link", { name: "查看事件监测" }).getAttribute("href")).toBe(
      "/research/event-radar",
    );
    expect(screen.getByRole("link", { name: "同步事件数据" }).getAttribute("href")).toBe(
      "/data/runs",
    );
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
    expect(screen.getByText("置信度 100.00%")).toBeTruthy();
    expect(screen.queryByText("1.0000")).toBeNull();
    expect(screen.getByText("最近 3 个交易日收盘价涨幅超过 0.0300。")).toBeTruthy();
  });

  it("没有策略信号时展示空态", async () => {
    apiMocks.fetchSignals.mockResolvedValue([]);

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无策略信号" })).toBeTruthy();
      expect(
        screen.getByText(
          "暂无策略信号。先确认标的仍在观察池，再回到策略验证生成可复查的低频交易依据。",
        ),
      ).toBeTruthy();
    });
    expect(screen.queryByText("暂无策略信号。")).toBeNull();
    expect(screen.getByRole("link", { name: "查看信号台" }).getAttribute("href")).toBe(
      "/research/signal-desk",
    );
    expect(screen.getByRole("link", { name: "管理标的池" }).getAttribute("href")).toBe(
      "/research/instrument-pool",
    );
  });
});
