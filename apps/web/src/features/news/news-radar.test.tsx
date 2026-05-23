import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchNewsArticles: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { NewsRadar } from "./news-radar";

const article = {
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
};

describe("新闻公告雷达", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchNewsArticles.mockResolvedValue([article]);
  });

  it("展示新闻标题、来源、证券代码、事件类型、重要性和发布时间", async () => {
    render(<NewsRadar accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchNewsArticles).toHaveBeenCalledWith("access-token", {
        limit: 50,
      });
    });

    expect(screen.getByRole("heading", { name: "事件监测" })).toBeTruthy();
    expect(screen.getByText("浦发银行发布年度报告")).toBeTruthy();
    expect(screen.getByText("exchange_notice")).toBeTruthy();
    expect(screen.getByText("CN / 600000.SS")).toBeTruthy();
    expect(screen.getByText("earnings")).toBeTruthy();
    expect(screen.getByText("重要性 4")).toBeTruthy();
    expect(screen.getByText("2026/5/15 17:30:00")).toBeTruthy();
  });

  it("用户可以按证券代码和事件类型筛选", async () => {
    render(<NewsRadar accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("浦发银行发布年度报告")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("证券代码"), {
      target: { value: "600000.SS" },
    });
    fireEvent.change(screen.getByLabelText("事件类型"), {
      target: { value: "earnings" },
    });
    fireEvent.click(screen.getByRole("button", { name: "筛选" }));

    await waitFor(() => {
      expect(apiMocks.fetchNewsArticles).toHaveBeenLastCalledWith("access-token", {
        symbol: "600000.SS",
        eventType: "earnings",
        limit: 50,
      });
    });
  });

  it("API 返回空列表时展示空态", async () => {
    apiMocks.fetchNewsArticles.mockResolvedValue([]);

    render(<NewsRadar accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无新闻公告。")).toBeTruthy();
    });
  });

  it("API 请求失败时展示错误态", async () => {
    apiMocks.fetchNewsArticles.mockRejectedValue(new Error("新闻公告加载失败。"));

    render(<NewsRadar accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("新闻公告加载失败。")).toBeTruthy();
    });
  });
});
