import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  createDataProductRun: vi.fn(),
  fetchDataPipelineLineage: vi.fn(),
  fetchDataProductWorkspace: vi.fn(),
}));

const sonnerMock = vi.hoisted(() => ({
  toast: Object.assign(vi.fn(), {
    error: vi.fn(),
    info: vi.fn(),
    success: vi.fn(),
  }),
}));

vi.mock("@/lib/api/data-products", () => apiMocks);
vi.mock("next/navigation", () => ({
  usePathname: () => "/data/products",
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("sonner", () => ({
  Toaster: () => <div data-testid="sonner-toaster" />,
  toast: sonnerMock.toast,
}));

import { NotificationProvider } from "@/components/ui/notification";

import { DataProductCenter } from "./data-product-center";

const workspace = {
  products: [
    {
      code: "cn_a_daily_bars",
      version: 1,
      name: "A 股日频行情",
      description: "可复现的日 K 数据产品。",
      category: "market_data",
      owner: "data-platform",
      status: "active",
      market: "CN_A",
      frequency: "1d",
      timezone: "Asia/Shanghai",
      storage_kind: "parquet",
      schema_definition: {},
      primary_key: ["market", "symbol", "trade_date"],
      entity_keys: ["market", "symbol"],
      time_fields: ["trade_date", "known_at"],
      acquisition_modes: ["incremental", "backfill", "snapshot"],
      provider_order: ["tushare", "akshare"],
      latest_run_status: "succeeded",
      latest_snapshot_id: "snapshot-1",
      latest_snapshot_at: "2026-07-24T09:00:00+08:00",
      latest_release_alias: "research",
      quality_status: "passed",
      readiness: "research_ready",
      row_count: 2,
    },
    {
      code: "cn_a_trade_calendar",
      version: 1,
      name: "A 股交易日历",
      description: "可复现的交易日与休市日数据产品。",
      category: "reference_data",
      owner: "data-platform",
      status: "active",
      market: "CN_A",
      frequency: "1d",
      timezone: "Asia/Shanghai",
      storage_kind: "parquet",
      schema_definition: {},
      primary_key: ["market", "trade_date"],
      entity_keys: ["market"],
      time_fields: ["trade_date", "known_at"],
      acquisition_modes: ["incremental", "backfill", "replay", "snapshot"],
      provider_order: ["tushare"],
      latest_run_status: null,
      latest_snapshot_id: "calendar-snapshot-1",
      latest_snapshot_at: "2026-07-24T09:00:00+08:00",
      latest_release_alias: "research",
      quality_status: "passed",
      readiness: "research_ready",
      row_count: 365,
    },
    {
      code: "cn_a_trading_statuses",
      version: 1,
      name: "A 股证券交易状态",
      description: "按证券记录正常交易、停牌与复牌状态。",
      category: "market_state",
      owner: "data-platform",
      status: "active",
      market: "CN_A",
      frequency: "event",
      timezone: "Asia/Shanghai",
      storage_kind: "parquet",
      schema_definition: {},
      primary_key: ["market", "instrument_id", "effective_at", "known_at"],
      entity_keys: ["market", "instrument_id"],
      time_fields: ["effective_at", "known_at", "ingested_at"],
      acquisition_modes: ["incremental", "backfill", "replay", "snapshot"],
      provider_order: ["tushare"],
      latest_run_status: null,
      latest_snapshot_id: null,
      latest_snapshot_at: null,
      latest_release_alias: null,
      quality_status: "not_evaluated",
      readiness: "not_ready",
      row_count: 0,
    },
    {
      code: "cn_a_adj_factors",
      version: 1,
      name: "A 股复权因子",
      description: "逐证券、逐交易日的点时复权因子。",
      category: "market_data",
      owner: "data-platform",
      status: "active",
      market: "CN_A",
      frequency: "1d",
      timezone: "Asia/Shanghai",
      storage_kind: "parquet",
      schema_definition: {},
      primary_key: ["instrument_id", "trade_date", "source_hash"],
      entity_keys: ["instrument_id", "market", "symbol"],
      time_fields: ["trade_date", "known_at", "ingested_at"],
      acquisition_modes: ["incremental", "backfill", "replay", "snapshot"],
      provider_order: ["tushare", "akshare"],
      latest_run_status: null,
      latest_snapshot_id: null,
      latest_snapshot_at: null,
      latest_release_alias: null,
      quality_status: "not_evaluated",
      readiness: "not_ready",
      row_count: 0,
    },
    {
      code: "cn_a_corporate_actions",
      version: 1,
      name: "A 股公司行动",
      description: "分红送转等公司行动的点时版本。",
      category: "reference_event",
      owner: "data-platform",
      status: "active",
      market: "CN_A",
      frequency: "event",
      timezone: "Asia/Shanghai",
      storage_kind: "parquet",
      schema_definition: {},
      primary_key: [
        "instrument_id",
        "provider_code",
        "source_event_id",
        "source_hash",
      ],
      entity_keys: ["instrument_id", "market", "symbol"],
      time_fields: ["ex_date", "effective_at", "known_at", "ingested_at"],
      acquisition_modes: ["incremental", "backfill", "replay", "snapshot"],
      provider_order: ["tushare"],
      latest_run_status: null,
      latest_snapshot_id: null,
      latest_snapshot_at: null,
      latest_release_alias: null,
      quality_status: "not_evaluated",
      readiness: "not_ready",
      row_count: 0,
    },
  ],
  runs: [],
  snapshots: [],
  releases: [],
  summary: {
    product_count: 5,
    ready_count: 1,
    running_count: 0,
    failed_count: 0,
    snapshot_count: 0,
    quality_failed_count: 0,
  },
};

const pipelineRun = {
  id: "run-1",
  job_run_id: "job-1",
  product_code: "cn_a_daily_bars",
  mode: "backfill",
  status: "succeeded",
  scope: { provider_code: "tushare", symbols: ["600000.SH"] },
  release_alias: "research",
  stats: { row_count: 2 },
  error_code: null,
  error_message: null,
  started_at: "2026-07-24T09:00:00+08:00",
  finished_at: "2026-07-24T09:01:00+08:00",
  created_at: "2026-07-24T09:00:00+08:00",
};

describe("DataProductCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.fetchDataProductWorkspace.mockResolvedValue(workspace);
    apiMocks.createDataProductRun.mockResolvedValue({
      id: "run-1",
      job_run_id: "job-1",
      product_code: "cn_a_daily_bars",
      mode: "snapshot",
      status: "queued",
      scope: {},
      release_alias: "research",
      stats: {},
      error_code: null,
      error_message: null,
      started_at: null,
      finished_at: null,
      created_at: "2026-07-24T09:00:00+08:00",
    });
    apiMocks.fetchDataPipelineLineage.mockResolvedValue({
      pipeline_run_id: "run-1",
      product_code: "cn_a_daily_bars",
      raw_objects: [
        {
          id: "raw-1",
          provider_code: "tushare",
          object_key: "raw/tushare/daily/raw-1.json",
          media_type: "application/json",
          size_bytes: 256,
          sha256: "a".repeat(64),
          row_count: 2,
          request_summary: { api_name: "daily" },
          complete: true,
          created_at: "2026-07-24T09:00:00+08:00",
        },
      ],
      partitions: [
        {
          id: "partition-1",
          object_key: "canonical/cn_a_daily_bars/part-1.parquet",
          sha256: "b".repeat(64),
          schema_hash: "c".repeat(64),
          row_count: 2,
          partition_key: { market: "CN_A" },
          effective_start: "2026-07-23",
          effective_end: "2026-07-24",
          status: "ready",
          raw_object_ids: ["raw-1"],
        },
      ],
      snapshot_id: "snapshot-1",
      release_aliases: ["research"],
      consumers: [
        {
          consumer_type: "research_run",
          consumer_id: "research-run-1",
          name: "周频趋势验收",
          status: "completed",
          created_at: "2026-07-24T10:00:00+08:00",
        },
        {
          consumer_type: "risk_snapshot",
          consumer_id: "risk-snapshot-1",
          name: "组合风险快照 2026-07-24",
          status: "ready",
          created_at: "2026-07-24T10:05:00+08:00",
        },
        {
          consumer_type: "performance_daily",
          consumer_id: "performance-daily-1",
          name: "日度绩效 2026-07-24",
          status: "ready",
          created_at: "2026-07-24T10:10:00+08:00",
        },
        {
          consumer_type: "backtest_run",
          consumer_id: "backtest-run-1",
          name: "事件回测 公司行动事件策略",
          status: "completed",
          created_at: "2026-07-24T10:12:00+08:00",
        },
        {
          consumer_type: "rebalance_proposal",
          consumer_id: "rebalance-proposal-1",
          name: "再平衡建议 2026-07-24",
          status: "calculated",
          created_at: "2026-07-24T10:15:00+08:00",
        },
        {
          consumer_type: "order_plan",
          consumer_id: "order-plan-1",
          name: "订单草稿 CN/600000.SS",
          status: "risk_checked",
          created_at: "2026-07-24T10:20:00+08:00",
        },
      ],
    });
  });

  it("明确展示数据产品的获取、存储和使用契约", async () => {
    render(
      <NotificationProvider>
        <DataProductCenter accessToken="token" workspace="products" />
      </NotificationProvider>,
    );

    expect(await screen.findByRole("heading", { name: "A 股日频行情" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "获取方式" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "存储方式" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "使用方式" })).toBeTruthy();
    expect(screen.getByText(/research.*Release/)).toBeTruthy();
  });

  it("创建快照时提交异步 Pipeline 而不在页面内执行计算", async () => {
    render(
      <NotificationProvider>
        <DataProductCenter accessToken="token" workspace="products" />
      </NotificationProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "生成研究快照" }));

    await waitFor(() => {
      expect(apiMocks.createDataProductRun).toHaveBeenCalledWith(
        "token",
        "cn_a_daily_bars",
        expect.objectContaining({
          mode: "snapshot",
          release_alias: "research",
        }),
        expect.any(String),
      );
    });
    expect(sonnerMock.toast.success).toHaveBeenCalled();
  });

  it("创建增量获取 Pipeline 时提交数据源与证券范围", async () => {
    render(
      <NotificationProvider>
        <DataProductCenter accessToken="token" workspace="products" />
      </NotificationProvider>,
    );

    fireEvent.change(await screen.findByLabelText("证券代码"), {
      target: { value: "600000.sh, 000001.sz" },
    });
    fireEvent.click(screen.getByRole("button", { name: "创建获取 Pipeline" }));

    await waitFor(() => {
      expect(apiMocks.createDataProductRun).toHaveBeenCalledWith(
        "token",
        "cn_a_daily_bars",
        expect.objectContaining({
          mode: "incremental",
          provider_code: "tushare",
          symbols: ["600000.SH", "000001.SZ"],
          release_alias: "research",
        }),
        expect.any(String),
      );
    });
  });

  it("交易日历无需证券代码即可创建获取 Pipeline", async () => {
    render(
      <NotificationProvider>
        <DataProductCenter
          accessToken="token"
          initialProductCode="cn_a_trade_calendar"
          workspace="products"
        />
      </NotificationProvider>,
    );

    expect(await screen.findByRole("heading", { name: "A 股交易日历" })).toBeTruthy();
    expect(screen.queryByLabelText("证券代码")).toBeNull();
    expect(screen.queryByRole("option", { name: /AKShare/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "创建获取 Pipeline" }));

    await waitFor(() => {
      expect(apiMocks.createDataProductRun).toHaveBeenCalledWith(
        "token",
        "cn_a_trade_calendar",
        expect.objectContaining({
          mode: "incremental",
          provider_code: "tushare",
          symbols: [],
          start: null,
        }),
        expect.any(String),
      );
    });
  });

  it("公司行动要求证券范围且只暴露 TuShare 主源", async () => {
    render(
      <NotificationProvider>
        <DataProductCenter
          accessToken="token"
          initialProductCode="cn_a_corporate_actions"
          workspace="products"
        />
      </NotificationProvider>,
    );

    expect(await screen.findByRole("heading", { name: "A 股公司行动" })).toBeTruthy();
    expect(screen.getByLabelText("证券代码")).toBeTruthy();
    expect(screen.queryByRole("option", { name: /AKShare/ })).toBeNull();
  });

  it("展示 RawObject 到 Snapshot 与 Release 的运行血缘", async () => {
    apiMocks.fetchDataProductWorkspace.mockResolvedValue({
      ...workspace,
      runs: [pipelineRun],
    });
    render(
      <NotificationProvider>
        <DataProductCenter accessToken="token" workspace="runs" />
      </NotificationProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "查看" }));

    expect(
      await screen.findByRole("heading", { name: "Pipeline 输入输出血缘" }),
    ).toBeTruthy();
    expect(screen.getByText("raw/tushare/daily/raw-1.json")).toBeTruthy();
    expect(
      screen.getByText("canonical/cn_a_daily_bars/part-1.parquet"),
    ).toBeTruthy();
    expect(
      screen.getByRole("heading", { name: "下游消费者与影响范围" }),
    ).toBeTruthy();
    expect(screen.getByText("周频趋势验收")).toBeTruthy();
    expect(screen.getByText("组合风险快照 2026-07-24")).toBeTruthy();
    expect(screen.getByText(/风险快照 · risk-snapsho/)).toBeTruthy();
    expect(screen.getByText("日度绩效 2026-07-24")).toBeTruthy();
    expect(screen.getByText(/日度绩效 · performance-/)).toBeTruthy();
    expect(screen.getByText("事件回测 公司行动事件策略")).toBeTruthy();
    expect(screen.getByText(/事件回测 · backtest-run/)).toBeTruthy();
    expect(screen.getByText("再平衡建议 2026-07-24")).toBeTruthy();
    expect(screen.getByText(/再平衡建议 · rebalance-pr/)).toBeTruthy();
    expect(screen.getByText("订单草稿 CN\/600000.SS")).toBeTruthy();
    expect(screen.getByText(/订单草稿 · order-plan-1/)).toBeTruthy();
    expect(apiMocks.fetchDataPipelineLineage).toHaveBeenCalledWith(
      "token",
      "run-1",
    );
  });
});
