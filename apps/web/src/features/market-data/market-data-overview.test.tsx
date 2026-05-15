import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  fetchDailyBars: vi.fn(),
  fetchIngestionJobs: vi.fn(),
  fetchQualityResults: vi.fn(),
}));

vi.mock("@/lib/api-client", () => apiMocks);

import { MarketDataOverview } from "./market-data-overview";

const provider = {
  id: "provider-1",
  code: "csv-daily-bars",
  name: "CSV Daily Bars",
  provider_type: "csv",
  is_active: true,
};

const job = {
  id: "job-1",
  job_type: "daily_bars",
  status: "completed",
  started_at: "2026-05-15T01:00:00Z",
  finished_at: "2026-05-15T01:01:00Z",
  source_path: "daily_bars.csv",
  message: "导入完成。",
  provider,
};

describe("MarketDataOverview", () => {
  beforeEach(() => {
    apiMocks.fetchIngestionJobs.mockResolvedValue([job]);
    apiMocks.fetchDailyBars.mockResolvedValue([
      {
        id: "bar-1",
        market: "CN",
        symbol: "600000.SS",
        trade_date: "2026-05-14",
        open: "10.0000",
        high: "10.6000",
        low: "9.9000",
        close: "10.5000",
        volume: 1_200_000,
        amount: "12345678.9000",
      },
    ]);
    apiMocks.fetchQualityResults.mockResolvedValue([
      {
        id: "quality-1",
        market: "CN",
        symbol: "600000.SS",
        trade_date: "2026-05-15",
        check_code: "MISSING_DAILY_BAR",
        severity: "error",
        message: "缺少开市日行情。",
        details: {},
        job,
      },
    ]);
  });

  it("loads ingestion jobs, daily bars, and quality results", async () => {
    render(<MarketDataOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(apiMocks.fetchIngestionJobs).toHaveBeenCalledWith("access-token");
      expect(apiMocks.fetchDailyBars).toHaveBeenCalledWith("access-token", {
        end: "2026-05-15",
        market: "CN",
        start: "2026-05-14",
        symbol: "600000.SS",
      });
      expect(apiMocks.fetchQualityResults).toHaveBeenCalledWith("access-token", {
        severity: "error",
      });
    });

    expect(screen.getByRole("heading", { name: "行情数据" })).toBeTruthy();
    expect(screen.getByText("csv-daily-bars")).toBeTruthy();
    expect(screen.getByText("600000.SS")).toBeTruthy();
    expect(screen.getByText("10.5000")).toBeTruthy();
    expect(screen.getByText("MISSING_DAILY_BAR")).toBeTruthy();
    expect(screen.getByText("缺少开市日行情。")).toBeTruthy();
  });

  it("shows empty states for all three surfaces", async () => {
    apiMocks.fetchIngestionJobs.mockResolvedValue([]);
    apiMocks.fetchDailyBars.mockResolvedValue([]);
    apiMocks.fetchQualityResults.mockResolvedValue([]);

    render(<MarketDataOverview accessToken="access-token" />);

    await waitFor(() => {
      expect(screen.getByText("暂无采集任务。")).toBeTruthy();
      expect(screen.getByText("暂无日 K 数据。")).toBeTruthy();
      expect(screen.getByText("暂无质量问题。")).toBeTruthy();
    });
  });
});
