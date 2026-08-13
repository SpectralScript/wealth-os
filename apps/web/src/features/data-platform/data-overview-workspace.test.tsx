import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import { DataOverviewWorkspace } from "@/features/data-platform/data-overview-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

describe("数据管理总览", () => {
  it("汇总真实来源、资产、质量、运行、快照和发布状态", async () => {
    const methods = {
      listAssets: vi.fn().mockResolvedValue({
        items: [
          {
            asset_key: "cn_a_daily_bars",
            asset_kind: "fact",
            classification: "internal",
            created_at: "2026-08-01T00:00:00Z",
            description: "A 股日行情",
            domain: "market",
            id: "asset-1",
            lifecycle_status: "active",
            name: "A 股日行情",
            owner: "data-team",
            visibility: "internal",
          },
        ],
        next_cursor: null,
        total: 1,
      }),
      listQualityIssues: vi.fn().mockResolvedValue({
        items: [
          {
            created_at: "2026-08-12T00:00:00Z",
            data_asset_id: "asset-1",
            description: "行情存在缺口。",
            id: "issue-1",
            status: "open",
            title: "行情缺失待复核",
          },
        ],
        next_cursor: null,
        total: 1,
      }),
      listReleases: vi.fn().mockResolvedValue({
        items: [
          {
            channel: "research",
            generation: 2,
            id: "release-1",
            published_at: "2026-08-12T00:00:00Z",
          },
        ],
        next_cursor: null,
        total: 1,
      }),
      listRuns: vi.fn().mockResolvedValue({
        items: [
          {
            asset_key: "cn_a_daily_bars",
            created_at: "2026-08-12T00:00:00Z",
            degraded: false,
            id: "run-1",
            run_target: "end_to_end",
            status: "succeeded",
          },
        ],
        next_cursor: null,
        total: 1,
      }),
      listSnapshots: vi.fn().mockResolvedValue({
        items: [{ id: "snapshot-1" }],
        next_cursor: null,
        total: 1,
      }),
      listSources: vi.fn().mockResolvedValue({
        items: [
          {
            allowed_actions: ["view"],
            source: {
              connector_code: "akshare",
              health_status: "healthy",
              id: "source-1",
              last_checked_at: "2026-08-12T00:00:00Z",
              name: "AKShare 主来源",
            },
          },
        ],
        next_cursor: null,
        total: 1,
      }),
    };
    mockedUseDataPlatformClient.mockReturnValue({
      client: methods as unknown as DataPlatformClient,
      isAuthenticated: true,
    });

    renderWithQuery(<DataOverviewWorkspace />);

    expect(await screen.findByRole("heading", { name: "数据管理" })).toBeTruthy();
    expect(await screen.findByText(/1 个质量问题、0 个异常来源/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /管理外部数据源/ }).getAttribute("href")).toBe(
      "/data/sources",
    );
    expect(screen.getByRole("link", { name: /A 股日行情/ }).getAttribute("href")).toBe(
      "/data/assets/cn_a_daily_bars",
    );
    expect(screen.getByText(/最近发布：research · 第 2 代/)).toBeTruthy();
    expect(methods.listQualityIssues).toHaveBeenCalledWith(
      { issueStatus: "open", limit: 5 },
      expect.anything(),
    );
  });

  it("未登录时不发起数据请求", () => {
    mockedUseDataPlatformClient.mockReturnValue({ client: null, isAuthenticated: false });

    renderWithQuery(<DataOverviewWorkspace />);

    expect(screen.getByText("登录后才能查看数据管理总览。")).toBeTruthy();
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>,
  );
}
