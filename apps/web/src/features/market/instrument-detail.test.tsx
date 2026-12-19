import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NotificationProvider } from "@/components/ui/notification";
import { ApiClientError } from "@/lib/api/core";

const apiMocks = vi.hoisted(() => ({
  fetchInstrumentLifecycleEvents: vi.fn(),
  fetchInstrument: vi.fn(),
  fetchInstrumentProfile: vi.fn(),
  fetchNewsArticles: vi.fn(),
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
vi.mock("./instrument-market-dialog", () => ({
  useInstrumentMarketDialog: () => null,
  InlineInstrumentMarket: ({ target, dayContext }: {
    target: { symbol: string }; dayContext: (day: string) => React.ReactNode;
  }) => <><p>行情代码 {target.symbol}</p>{dayContext("2026-05-15")}</>,
}));

import { marketPublicationDate } from "./instrument-event-date";
import * as directory from "./stock-label";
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
          content_excerpt: "年度报告显示资产质量保持稳定。",
        },
        instrument_links: [{ market: "CN", symbol: "600000.SS" }],
      },
    ]);
  });

  it("返回入口指向可用的研究项目页", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    const backLink = await screen.findByRole("link", { name: "返回研究项目" });

    expect(backLink.getAttribute("href")).toBe("/research/projects");
  });

  it("使用交易所行情代码打开详情首屏的共享行情区", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    const market = await screen.findByRole("region", { name: "标的行情与走势" });
    expect(within(market).getByText("行情代码 600000.SH")).toBeTruthy();
  });

  it("标的不存在时展示带恢复路径的错误状态", async () => {
    apiMocks.fetchInstrumentProfile.mockRejectedValue(new Error("未找到该证券。"));

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    expect(await screen.findByRole("heading", { name: "无法加载标的详情" })).toBeTruthy();
    expect(
      screen.getByText(
        "未找到该证券。请核对市场和证券代码，或检查标准数据中的证券主数据。",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看证券主数据" }).getAttribute("href")).toBe(
      "/data/assets?item=cn_a_instruments",
    );
    expect(apiMocks.fetchInstrument).not.toHaveBeenCalled();
  });

  it.each([404, 403])("档案返回 %i 时仅在确实缺档时使用受管目录", async (status) => {
    const lookup = vi.spyOn(directory, "useSecurityDirectory").mockReturnValue(
      directory.createSecurityDirectory({ "511010.SH": "国债 ETF" }, [], ["511010.SH"]),
    );
    try {
      apiMocks.fetchInstrumentProfile.mockRejectedValueOnce(
        await ApiClientError.fromResponse(new Response(null, { status })),
      );
      render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="511010.SH" />);
      if (status === 404) {
        expect(await screen.findByText("行情代码 511010.SH")).toBeTruthy();
        expect(screen.getByText(/暂无本地证券档案/)).toBeTruthy();
      } else {
        expect(await screen.findByText("无法加载标的详情")).toBeTruthy();
        expect(screen.queryByText(/行情代码/)).toBeNull();
      }
    } finally {
      lookup.mockRestore();
    }
  });

  it("画像服务异常时保留证券基本档案并标明缺失资料", async () => {
    apiMocks.fetchInstrumentProfile.mockRejectedValueOnce(
      await ApiClientError.fromResponse(new Response(null, { status: 500 })),
    );
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    expect(await screen.findByRole("heading", { name: "浦发银行", level: 1 })).toBeTruthy();
    expect(screen.getByText("档案日 K、代码历史和公司行动暂时无法读取。")).toBeTruthy();
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "行情核验" }));
    expect(screen.getByRole("heading", { name: "暂时无法读取日 K 数据" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "暂无公司行动" })).toBeNull();
    expect(apiMocks.fetchInstrument).toHaveBeenCalledWith("access-token", "CN", "600000.SS");
  });

  it("新闻读取失败时仍展示已读取的行情", async () => {
    apiMocks.fetchNewsArticles.mockRejectedValueOnce(new Error("新闻读取失败"));
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    expect(await screen.findByRole("heading", { name: "暂时无法读取新闻公告" })).toBeTruthy();
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "行情核验" }));
    expect(screen.getByRole("table", { name: "最近日 K" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "无法加载标的详情" })).toBeNull();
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

    fireEvent.mouseDown(await screen.findByRole("tab", { name: "行情核验" }));
    expect(screen.getByRole("heading", { name: "最近日 K" })).toBeTruthy();
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "证券档案" }));
    expect(screen.getByText("股票")).toBeTruthy();
    expect(screen.getByText("上市")).toBeTruthy();
    expect(screen.queryByText("stock")).toBeNull();
    expect(screen.queryByText("listed")).toBeNull();
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "行情核验" }));
    expect(screen.getAllByText("2026-05-15").length).toBeGreaterThan(0);
    const dailyBars = within(screen.getByRole("table", { name: "最近日 K" }));
    expect(dailyBars.getByRole("columnheader", { name: "开盘" })).toBeTruthy();
    expect(dailyBars.getByRole("columnheader", { name: "收盘" })).toBeTruthy();
    for (const name of ["10.50", "11.20", "12,345", "138,264.00"]) {
      expect(dailyBars.getByRole("cell", { name })).toBeTruthy();
    }
  });

  it("展示永久证券标识、代码有效期和公司行动修订", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    fireEvent.mouseDown(await screen.findByRole("tab", { name: "证券档案" }));
    expect(
      await screen.findByRole("heading", { name: "证券身份与代码历史" }),
    ).toBeTruthy();
    expect(screen.getByText("instrument-1")).toBeTruthy();
    expect(screen.getByText("1999-11-10 至 当前")).toBeTruthy();
    expect(screen.getByText("交易代码")).toBeTruthy();
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "事件复盘" }));
    expect(screen.getByRole("heading", { name: "公司行动" })).toBeTruthy();
    expect(screen.getByText("现金分红")).toBeTruthy();
    expect(screen.getByText("已确认")).toBeTruthy();
    expect(screen.getByText("每股现金分红：0.12")).toBeTruthy();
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

    fireEvent.mouseDown(await screen.findByRole("tab", { name: "证券档案" }));
    expect(await screen.findByText("身份生命周期事件")).toBeTruthy();
    expect(await screen.findByText("已阻断")).toBeTruthy();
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

    fireEvent.mouseDown(await screen.findByRole("tab", { name: "行情核验" }));
    const freshness = within(await screen.findByRole("region", { name: "行情更新" }));
    expect(freshness.getByText("滞后")).toBeTruthy();
    expect(freshness.getByText("最新交易日")).toBeTruthy();
    expect(freshness.getByText("2026-05-15")).toBeTruthy();
    expect(freshness.getByText("预期交易日")).toBeTruthy();
    expect(freshness.getByText("2026-05-16")).toBeTruthy();
    expect(freshness.getByText("行情来源")).toBeTruthy();
    expect(freshness.getByText("csv-fixture")).toBeTruthy();
    expect(freshness.getByText("1 个开放质量问题")).toBeTruthy();
    expect(freshness.getByText("行情滞后")).toBeTruthy();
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

    fireEvent.mouseDown(await screen.findByRole("tab", { name: "行情核验" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无日 K 数据" })).toBeTruthy();
      expect(
        screen.getByText(
          "可在标准数据中核对已准备的行情范围和可用版本。",
        ),
      ).toBeTruthy();
    });
    expect(screen.queryByText("暂无日 K 数据。")).toBeNull();
    const recovery = within(screen.getByRole("group", { name: "标的日 K 数据恢复路径" }));
    expect(recovery.getByRole("link", { name: "查看行情数据" }).getAttribute("href")).toBe(
      "/data/assets?item=cn_a_daily_bars",
    );
    expect(recovery.getByRole("link", { name: "检查数据源" }).getAttribute("href")).toBe("/data/sources");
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
    expect(screen.getByRole("heading", { name: "浦发银行发布年度报告" })).toBeTruthy();
    expect(screen.getByText("年度报告显示资产质量保持稳定。")).toBeTruthy();
    expect(screen.getByText("业绩公告")).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看原文" }).getAttribute("href")).toBe(
      "https://example.test/notices/001.pdf",
    );
    expect(screen.queryByText("earnings")).toBeNull();
  });

  it("公告可定位同日档案日线，公司行动缺少对应日线时不借用邻近价格", async () => {
    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);
    expect(await screen.findByText("档案无当日日 K")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /同日事件 1/ }));
    expect(screen.queryByRole("table", { name: "公司行动" })).toBeNull();
    expect(screen.getByText(/已载入的同日事件/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "核对 2026-05-15 日 K" }));
    expect(screen.getByText(/仅显示 2026-05-15/)).toBeTruthy();
    expect(screen.getByRole("table", { name: "最近日 K" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "显示全部交易日" }));
    expect(screen.queryByText(/仅显示 2026-05-15/)).toBeNull();
  });

  it("没有关联新闻公告时展示空态", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);

    render(<InstrumentDetail accessToken="access-token" marketCode="CN" symbol="600000.SS" />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "暂无关联新闻公告" })).toBeTruthy();
      expect(
        screen.getByText(
          "可检查公告来源，或到研究项目查看人工登记的事件。",
        ),
      ).toBeTruthy();
    });
    expect(screen.queryByText("暂无关联新闻公告。")).toBeNull();
    expect(screen.getByRole("link", { name: "查看研究事件" }).getAttribute("href")).toBe(
      "/research/events",
    );
    expect(screen.getByRole("link", { name: "检查公告来源" }).getAttribute("href")).toBe(
      "/data/sources",
    );
  });

});


it("仅按市场当地自然日关联公告，不推定无时区的发布日期", () => {
  expect(marketPublicationDate("2026-05-14T17:00:00Z", "Asia/Shanghai")).toBe("2026-05-15");
  expect(marketPublicationDate("2026-05-14T17:00:00Z", "America/New_York")).toBe("2026-05-14");
  expect(marketPublicationDate("2026-05-14T17:00:00", "Asia/Shanghai")).toBeNull();
  expect(marketPublicationDate("2026-05-14T17:00:00Z", "invalid")).toBeNull();
});
