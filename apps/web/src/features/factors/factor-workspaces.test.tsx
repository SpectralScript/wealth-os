import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { parseFactorCatalogQuery } from "./factor-catalog-query";
import { FactorCatalogWorkspace } from "./factor-catalog-workspace";
import { FactorDetailWorkspace } from "./factor-detail-workspace";

const mocks = vi.hoisted(() => ({ catalog: vi.fn(), detail: vi.fn(), configurations: vi.fn(), select: vi.fn(), publication: vi.fn(), publications: vi.fn(), preview: vi.fn(), runs: vi.fn(), runDetail: vi.fn(), runResult: vi.fn(), role: "viewer" }));
vi.mock("@/lib/api/program-runs", () => ({ fetchRuns: mocks.runs, fetchRunDetail: mocks.runDetail, readRunResult: mocks.runResult }));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "viewer-token", user: { id: "viewer", roles: [mocks.role] } }),
}));
vi.mock("@/lib/api/factor-catalog", () => ({
  fetchFactorCatalog: mocks.catalog, fetchFactorDetail: mocks.detail,
  fetchFactorPublication: mocks.publication, fetchFactorPublications: mocks.publications, fetchFactorPreview: mocks.preview,
}));

vi.mock("@/lib/api/data-platform", () => ({
  DataPlatformClient: class {
    listInputConfigurations = mocks.configurations;
  },
}));

const valuation = { code: "F01", name: "价值估值", group_code: "I", group_name: "公司基本面", description: "相对价格水平。" };
const quality = { code: "F02", name: "盈利质量", group_code: "I", group_name: "公司基本面", description: "利润及现金流质量。" };
const earnings = { code: "F07", name: "盈利预期", group_code: "I", group_name: "公司基本面", description: "已披露盈利预期。" };
const market = { code: "F21", name: "市场状态与风格", group_code: "V", group_name: "市场与宏观环境", description: "市场风险偏好。" };
const available = {
  name: "book_to_price",
  description: "市净率倒数。",
  meaning: "衡量账面权益相对价格的高低。",
  definition_hash: "sha256:book-to-price",
  availability_reason: null,
  category: valuation,
};
const selection = (query: string) => parseFactorCatalogQuery(new URLSearchParams(query));
const availableLabel = "BP · 账面市值比";
const bp = { code: "BP", name: "账面市值比", field: "book_to_price", status: "registered", formula: "归母净资产／总市值", note: "保留符号。" } as const;
const fwdEp = { code: "FWD_EP", name: "预期盈利收益率", field: null, status: "missing_dependencies", formula: "预测盈利／总市值", note: "缺少年报预测。" } as const;
const residual = { code: "VAL_RESIDUAL", name: "估值回归残差", field: "fundamental_valuation_residual", status: "fixed_cross_section", formula: "实际估值减拟合估值", note: "使用固定历史股票池。" } as const;
const roic = { code: "ROIC", name: "投入资本回报率", field: "nopat_to_average_invested_capital_ttm", status: "registered", formula: "税后经营利润 TTM／平均投入资本", note: "异常税率留空。" } as const;
const core = { code: "CORE_PROFIT", name: "扣非利润占比", field: "core_profit_share_annual", status: "registered", formula: "同一年度扣非净利润／归母净利润", note: "使用年报。" } as const;
const blocked = {
  name: "report_factor",
  description: "报告期测试定义。",
  category: earnings,
  definition_hash: "sha256:report-factor",
  availability_reason: "报告期特征尚未声明按披露时间展开的规则。",
};
const report = {
  code: "REPORT_FACTOR", name: "报告期因子", field: blocked.name, status: "registered",
  formula: blocked.description, note: "",
} as const;
const disclosedRoe = {
  code: "RETURN_ON_EQUITY", name: "披露净资产收益率", field: "return_on_equity", status: "registered",
  formula: "取报告期已披露的净资产收益率。", note: "",
} as const;

const detail: OpenApiSchemas["FactorDetailRead"] = {
  source_identity: "sha256:source",
  factor: blocked,
  coverage: report,
  object_types: ["stock"],
  etf_dependencies: [],
  metadata: {
    factor_id: blocked.name, description: "", roles: [], expected_direction: "unknown",
    candidate_horizons: [], sources: [{ title: "Wealth Quant 因子库", url: null }],
    research_status: "draft", output_frequency: "daily", native_frequency: null,
    observation_timing: "end_of_day", availability_rule: "all_input_known_at_lte_reference_time",
    input_missing_policies: ["propagate"], requires_history_start: false,
    warmup_sessions: null, intermediate_factors: [],
  },
  output_column: "report_factor",
  version: 1,
  calculation_id: "identity",
  parameters: { field: "declared_input" },
  dependencies: [{ column: "declared_input", sources: ["fundamental_metrics"], frequency: "report", observation_lag_sessions: 0 }],
  fields: [{ name: "report_factor", type: "double", nullable: true, unit: null }],
  window_length: 1,
  window_unit: "observations",
  minimum_observations: 1,
  window_end_lag: 0,
  calendar_id: null,
  knowledge_time_field: "known_at",
  eligibility_lag_sessions: 0,
  adjustment: "not_applicable",
  hypothesis: null,
  assumptions: [],
  invalidation_conditions: [],
};

function detailView(name: string) {
  return view(<FactorDetailWorkspace name={name} onSelect={mocks.select} onClose={vi.fn()} onRestoreFocus={vi.fn()} />);
}

function view(element: ReactNode) {
  return render(<QueryClientProvider client={new QueryClient()}>{element}</QueryClientProvider>);
}

describe("因子目录和详情", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mocks.role = "viewer";
    mocks.publications.mockResolvedValue([]);
    mocks.preview.mockResolvedValue({ state: "no_data", rows: [] });
    mocks.runs.mockResolvedValue({ items: [], next_cursor: null });
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source",
      categories: [valuation, quality, earnings, market], research_card_counts: { F21: 1 },
      entries: [
        { category: valuation, definition: available, object_types: ["stock"], coverage: bp, factor_id: "security.value.book_to_price", window: null, value_transform: null, is_default_definition: true },
        { category: valuation, definition: null, object_types: ["stock"], coverage: fwdEp, factor_id: "security.value.forward_earnings_yield", window: null, value_transform: null, is_default_definition: true },
        { category: valuation, definition: { ...available, name: residual.field, meaning: null }, object_types: ["stock"], coverage: residual, factor_id: "security.value.fundamental_valuation_residual", window: null, value_transform: null, is_default_definition: true },
        { category: quality, definition: { ...available, category: quality, name: roic.field }, object_types: ["stock"], coverage: roic, factor_id: "security.quality.return_on_invested_capital", window: null, value_transform: null, is_default_definition: true },
        { category: quality, definition: { ...available, category: quality, name: core.field }, object_types: ["stock"], coverage: core, factor_id: "security.quality.core_profit_share", window: null, value_transform: null, is_default_definition: true },
        { category: quality, definition: { ...available, category: quality, name: disclosedRoe.field }, object_types: ["stock"], coverage: disclosedRoe, factor_id: "security.quality.return_on_equity", window: null, value_transform: null, is_default_definition: true },
        { category: earnings, definition: blocked, object_types: ["stock"], coverage: report, factor_id: "security.expectation.report_factor", window: null, value_transform: null, is_default_definition: true },
      ] satisfies OpenApiSchemas["FactorCatalogEntryRead"][],
    });
    mocks.detail.mockResolvedValue(detail);
    mocks.configurations.mockResolvedValue({ items: [], next_cursor: null });
  });

  afterEach(() => window.history.replaceState(null, "", "/"));

  it("按真实定义搜索并在空结果后恢复", async () => {
    view(<FactorCatalogWorkspace />);
    expect((await screen.findByRole("link", { name: availableLabel })).getAttribute("href")).toBe("/quant/factors?factor=security.value.book_to_price");
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "报告期" } });
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    expect(screen.getByText(blocked.availability_reason)).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "未匹配" } });
    expect(await screen.findByText("没有符合条件的因子")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.getByRole("link", { name: availableLabel })).toBeTruthy();
  });

  it("同一模板只展示一行，按其他周期搜索并从详情切换", async () => {
    const category = { ...quality, code: "F09", name: "动量与趋势" };
    const defaultFactor = { ...available, name: "total_return_20d", category };
    const short = { ...bp, code: "TOTAL_RETURN_5D", name: "五日动量", field: "total_return_5d" };
    const canonical = { ...bp, code: "MOM_N", name: "多周期动量", field: defaultFactor.name };
    const window_template = {
      key: "momentum", default_field: defaultFactor.name,
      variants: [
        { value: "5d", label: "5 日", field: short.field, code: short.code, name: short.name },
        { value: "20d", label: "20 日", field: canonical.field, code: canonical.code, name: canonical.name },
      ],
    };
    mocks.catalog.mockResolvedValue({
      source_identity: "source", categories: [category], research_card_counts: {},
      entries: [
        { category, coverage: canonical, definition: defaultFactor, object_types: ["stock"],
          factor_id: "security.momentum.return", window: "20d", is_default_definition: true },
      ],
      window_templates: [window_template],
    });
    view(<FactorCatalogWorkspace />);
    expect((await screen.findByRole("link", { name: "MOM_N · 多周期动量" })).getAttribute("href"))
      .toBe("/quant/factors?factor=security.momentum.return");
    expect(screen.queryByRole("link", { name: "TOTAL_RETURN_5D · 五日动量" })).toBeNull();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "TOTAL_RETURN_5D" } });
    expect(await screen.findByRole("link", { name: "MOM_N · 多周期动量" })).toBeTruthy();
    const parameter_options = window_template.variants.map(({ field, label }) => ({ definition_id: field, label }));
    mocks.detail.mockImplementation(async (_token, _name, _signal, parameters) => ({
      ...detail, coverage: canonical, window_template, parameter_options,
      factor: parameters?.window === "5d"
        ? { ...defaultFactor, name: short.field, definition_hash: "sha256:five-day" }
        : defaultFactor,
    }));
    fireEvent.click(await screen.findByRole("link", { name: "MOM_N · 多周期动量" }));
    const button = await screen.findByRole("button", { name: /因子参数/ });
    expect(mocks.preview).not.toHaveBeenCalled();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子评估" }), { button: 0 });
    await waitFor(() => expect(mocks.preview).toHaveBeenCalledWith("viewer-token", defaultFactor.name,
      { view: "report" }, expect.any(AbortSignal)));
    expect(within(screen.getByRole("tabpanel")).queryByRole("button", { name: /因子参数/ })).toBeNull();
    fireEvent.click(button);
    fireEvent.click(await screen.findByRole("button", { name: "5 日", pressed: false }));
    const target = new URLSearchParams(window.location.search);
    expect(target.get("factor")).toBe("security.momentum.return");
    expect(target.get("window")).toBe("5d");
    await waitFor(() => expect(mocks.preview).toHaveBeenLastCalledWith("viewer-token", short.field,
      { view: "report" }, expect.any(AbortSignal)));
    expect(mocks.preview).toHaveBeenCalledTimes(2);
  });

  it("展示受限原因、报告期依赖和未声明单位", async () => {
    detailView(blocked.name);
    expect(await screen.findByRole("heading", { name: "REPORT_FACTOR · 报告期因子" })).toBeTruthy();
    expect(await screen.findByText(blocked.availability_reason)).toBeTruthy();
    expect(screen.getByText("未注明")).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "数据依赖" }), { button: 0 });
    expect(within(screen.getByRole("table", { name: "因子依赖" })).getByText("报告期")).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "因子依赖" })).getByText("declared_input")).toBeTruthy();
  });

  it("展示计算窗口与候选预测周期，研究阶段使用独立的生命周期入口", async () => {
    mocks.detail.mockResolvedValue({
      ...detail,
      hypothesis: "趋势可能在部分市场环境中延续。",
      metadata: {
        ...detail.metadata,
        roles: ["alpha_candidate", "trend_indicator"],
        expected_direction: "conditional",
        candidate_horizons: [3, 5, 10, 20],
        intermediate_factors: ["fixed_intermediate"],
      },
    });
    detailView(blocked.name);
    expect(await screen.findByText("定义与观察规则")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "生命周期" })).toBeTruthy();
    expect(screen.getByText("条件性")).toBeTruthy();
    expect(screen.getByText("3、5、10、20 个交易日")).toBeTruthy();
    expect(screen.getByText("趋势可能在部分市场环境中延续。")).toBeTruthy();
    expect(screen.getByText("保留缺失")).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "数据依赖" }), { button: 0 });
    expect(screen.getByText("fixed_intermediate")).toBeTruthy();
  });

  it("首次进入因子评估时自动计算，短时间切换标签复用结果", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    mocks.preview.mockResolvedValue({
      state: "no_data", rows: [],
      sample_gaps: [{ object_type: "stock", missing_inputs: ["daily_indicators"] }],
    });
    detailView(available.name);
    await screen.findByRole("dialog", { name: availableLabel });
    expect(mocks.preview).not.toHaveBeenCalled();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子评估" }), { button: 0 });
    expect(await screen.findByText("缺少评估所需的标准数据")).toBeTruthy();
    expect(screen.getByText(/缺少标准数据 daily_indicators/)).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "概览" }), { button: 0 });
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子评估" }), { button: 0 });
    expect(mocks.publications).not.toHaveBeenCalled();
    expect(mocks.preview).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "应用研究范围" })).toBeNull();
  });

  it("有已发布报告时仍先显示动态评估，展开历史入口后才读取归档", async () => {
    mocks.role = "researcher";
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    const scope = { object_type: "stock", start: "2026-09-01", end: "2026-09-10", symbols: ["000001.SZ"] };
    const snapshot = { state: "available", scope,
      rows: [{ sample_date: "2026-09-01", entity_id: "000001.SZ", value: 0.1 }], evaluation: {
        mode: "cross_section", horizon: 20, paired_count: 12, ic: 0.1, rank_ic: 0.2,
        pearson_icir: 0.5, rank_icir: 0.8, long_short_return: 0.014, monotonicity: 0.6,
        sample_start: "2026-09-01", sample_end: "2026-09-10",
        coverage: { timing_status: "excluded", valid_count: 12, covered_entity_count: 4, expected_count: 16, coverage_rate: 0.75, late_count: 1, missing_timestamp_count: 0 },
        checks: { market_applicability: "pending", net_of_costs: "pending" },
        horizon_comparison: [{ horizon: 1, paired_count: 10, rank_ic: 0.1 }, { horizon: 5, paired_count: 10, rank_ic: null }],
        ic_series: [{ cross_section: "2026-09-01", ic: 0.1, rank_ic: 0.2, observation_count: 12 }],
        group_returns: [{ sample_date: "2026-09-01", returns: { "1": -0.004, "2": 0.01 }, excess_returns: { "1": -0.007, "2": 0.007 } }],
        charts: {
          coverage: [{ date: "2026-09-01", expected_count: 16, valid_count: 12, mature_count: 10 }],
          rank_ic_histogram: [{ lower: 0.1, upper: 0.2, count: 1 }],
          rank_ic_rolling: [], rolling_sections: 20, paired_count: 10, latest_pair_date: "2026-09-01",
          scatter: [{ date: "2026-09-01", entity_id: "000001.SZ", value: 2, percentile: 0.7, forward_return: 0.01 }],
        },
      },
    };
    const header = { id: "report-1", kind: "study", created_at: "2026-09-10T00:00:00Z", scope };
    mocks.preview.mockResolvedValue(snapshot);
    mocks.publications.mockResolvedValue([header]);
    mocks.publication.mockResolvedValue({ ...header, study: { ...snapshot, evaluation: {
      ...snapshot.evaluation, paired_count: 8, holdout_start: "2026-09-02",
    } } });
    detailView(available.name);
    await screen.findByRole("dialog", { name: availableLabel });
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子评估" }), { button: 0 });
    expect(await screen.findByRole("heading", { name: "动态评估" })).toBeTruthy();
    expect(screen.getByText("Rank ICIR", { selector: "dt" })).toBeTruthy();
    expect(screen.getByText("有效配对数").nextElementSibling?.textContent).toBe("12");
    expect(screen.getByText("实际覆盖标的数").nextElementSibling?.textContent).toBe("4");
    expect(screen.getByText("75%")).toBeTruthy();
    expect(screen.getByRole("figure", { name: "分组超额收益对比" })).toBeTruthy();
    expect(screen.getByText("+0.7%", { exact: true })).toBeTruthy();
    expect(screen.getByRole("table", { name: "预测周期对比" })).toBeTruthy();
    const analysisTabs = within(screen.getByRole("tablist", { name: "评估分析视图" }));
    fireEvent.mouseDown(analysisTabs.getByRole("tab", { name: "逐日截面" }), { button: 0 });
    expect(screen.getByRole("figure", { name: "覆盖与成熟样本" })).toBeTruthy();
    expect(screen.getByRole("table", { name: "IC 截面明细" })).toBeTruthy();
    fireEvent.mouseDown(analysisTabs.getByRole("tab", { name: "分布与分层" }), { button: 0 });
    expect(screen.getByRole("figure", { name: "Rank IC 分布" })).toBeTruthy();
    expect(screen.getByRole("figure", { name: "因子与远期收益" })).toBeTruthy();
    fireEvent.mouseDown(analysisTabs.getByRole("tab", { name: "验证证据" }), { button: 0 });
    expect(screen.getByText("已排除问题样本")).toBeTruthy();
    expect(screen.getByText(/最近成熟样本 2026-09-01/)).toBeTruthy();
    expect(screen.getByText("查看因子值曲线与明细")).toBeTruthy();
    expect(mocks.preview).toHaveBeenCalledTimes(1);
    expect(mocks.publications).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("查看已发布历史报告"));
    expect(await screen.findByText("留出样本 Rank IC")).toBeTruthy();
    expect(screen.getAllByText("有效配对数").map((item) => item.nextElementSibling?.textContent)).toContain("8");
    expect(screen.getByRole("button", { name: "下载研究报告" })).toBeTruthy();
    expect(mocks.publication).toHaveBeenCalledWith("viewer-token", "study", header.id, expect.any(AbortSignal));
    expect(mocks.preview).toHaveBeenCalledTimes(1);
  });

  it("重新打开相同因子的评估页时自动刷新已过期结果", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    const queryClient = new QueryClient();
    const modal = <FactorDetailWorkspace name={available.name} onSelect={mocks.select} onClose={vi.fn()} onRestoreFocus={vi.fn()} />;
    const scene = (open: boolean) => <QueryClientProvider client={queryClient}>{open ? modal : null}</QueryClientProvider>;
    const { rerender } = render(scene(true));
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "因子评估" }), { button: 0 });
    await waitFor(() => expect(mocks.preview).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    rerender(scene(false));
    await queryClient.invalidateQueries({ queryKey: ["factor-dynamic-evaluation"], refetchType: "none" });
    rerender(scene(true));
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "因子评估" }), { button: 0 });
    await waitFor(() => expect(mocks.preview).toHaveBeenCalledTimes(2));
  });

  it("一次读取四个周期，切换详情时保持对比且无需重新请求", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    const horizon_comparison = [1, 5, 20, 60].map((horizon) => ({
      horizon, paired_count: 100 - horizon, rank_ic: horizon / 1000,
    }));
    const view = (horizon: number) => ({
      ...horizon_comparison.find((item) => item.horizon === horizon),
      mode: "cross_section" as const,
    });
    mocks.preview.mockResolvedValue({
      state: "available", rows: [],
      evaluation: { ...view(20), comparison_sample: "per_horizon", horizon_comparison },
      horizon_views: [view(1), view(5), view(60)],
    });
    detailView(available.name);
    await screen.findByRole("dialog", { name: availableLabel });
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子评估" }), { button: 0 });
    const selector = await screen.findByRole("combobox", { name: "报告预测周期" });
    expect(selector.textContent).toBe("20 日");
    const details = screen.getByRole("region", { name: "评估详情" });
    expect(await within(details).findByText(/20 个交易日远期收益/)).toBeTruthy();
    expect(screen.getAllByRole("combobox", { name: /周期/ })).toHaveLength(1);
    const comparison = screen.getByRole("table", { name: "预测周期对比" });
    expect(within(comparison).getAllByRole("row")).toHaveLength(5);
    const shortHorizon = within(comparison).getByRole("button", { name: "查看 5 日评估" });
    fireEvent.click(shortHorizon);
    expect(await within(details).findByText(/5 个交易日远期收益/)).toBeTruthy();
    expect(shortHorizon.getAttribute("aria-pressed")).toBe("true");
    fireEvent.keyDown(selector, { key: "ArrowDown" });
    expect((await screen.findAllByRole("option")).map((option) => option.textContent)).toEqual(
      ["1 日", "5 日", "20 日", "60 日"],
    );
    fireEvent.click(screen.getByRole("option", { name: "60 日" }));
    expect(await within(details).findByText(/60 个交易日远期收益/)).toBeTruthy();
    expect(screen.getByRole("table", { name: "预测周期对比" })).toBe(comparison);
    expect(within(details).getByText("有效配对数").nextElementSibling?.textContent).toBe("40");
    expect(mocks.preview).toHaveBeenCalledExactlyOnceWith("viewer-token", available.name,
      { view: "report" }, expect.any(AbortSignal));
  });

  it("先显示完整评估统计，展开后才读取同一报告的因子值", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    const report = {
      state: "available", rows: [], value_rows_total: 100,
      evaluated_at: "2026-09-10T06:00:00Z", sample_profile: "expanded",
    };
    mocks.preview.mockResolvedValueOnce({ ...report,
      evaluation: { horizon: 20, paired_count: 100, mode: "cross_section" },
    }).mockResolvedValueOnce({ ...report,
      rows: [
        { sample_date: "2026-09-01", entity_id: "600519.SH", value: 0.1 },
        { sample_date: "2026-09-02", entity_id: "600519.SH", value: null },
      ],
    });
    detailView(available.name);
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "因子评估" }), { button: 0 });
    expect(await screen.findByRole("heading", { name: "动态评估" })).toBeTruthy();
    expect(mocks.preview).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText("查看因子值曲线与明细"));
    const table = await screen.findByRole("table", { name: "因子计算结果" });
    expect(within(table).getAllByText("600519.SH")).toHaveLength(2);
    fireEvent.keyDown(screen.getByRole("combobox", { name: "数值图表" }), { key: "ArrowDown" });
    fireEvent.click(await screen.findByRole("option", { name: "样本分布" }));
    const chart = within(screen.getByRole("figure", { name: "因子值频数直方图" }));
    fireEvent.click(chart.getByRole("button", { name: /0\.1 · 1 条观测/ }));
    expect(within(table).getByText("2026-09-01")).toBeTruthy();
    expect(within(table).queryByText("2026-09-02")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "仅看无可用值" }));
    expect(within(table).getByText("2026-09-02")).toBeTruthy();
    expect(within(table).queryByText("2026-09-01")).toBeNull();
    expect(mocks.preview).toHaveBeenLastCalledWith("viewer-token", available.name,
      { view: "values" }, expect.any(AbortSignal));
    expect(mocks.preview).toHaveBeenCalledTimes(2);
  });

  it("读取超时保留报告，失去授权后收起报告", async () => {
    const { ApiClientError } = await import("@/lib/api/core");
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    mocks.preview.mockResolvedValueOnce({
      state: "available", rows: [], evaluation: { horizon: 20, paired_count: 123, mode: "cross_section" },
    }).mockRejectedValueOnce(new DOMException("timeout", "TimeoutError"))
      .mockRejectedValueOnce(new ApiClientError({
        category: "authorization", code: "forbidden", diagnostics: {}, message: "当前账号没有权限。",
        request_id: null, retryable: false, suggestion: "", title: "",
      }, 403));
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><FactorDetailWorkspace name={available.name}
      onSelect={mocks.select} onClose={vi.fn()} onRestoreFocus={vi.fn()} /></QueryClientProvider>);
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "因子评估" }), { button: 0 });
    expect(await screen.findByRole("heading", { name: "动态评估" })).toBeTruthy();
    await client.invalidateQueries({ queryKey: ["factor-dynamic-evaluation"] });
    expect(await screen.findByText("读取超时，请稍后重试。")).toBeTruthy();
    expect(screen.getByText("有效配对数").nextElementSibling?.textContent).toBe("123");
    fireEvent.click(screen.getByRole("button", { name: "重新读取" }));
    expect(await screen.findByText("当前账号没有权限。")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "动态评估" })).toBeNull();
  });

  it("先展示代表性样本，刷新后自动替换为全市场统计", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    const snapshot = { state: "available", rows: [],
      evaluation: { horizon: 20, paired_count: 192, mode: "cross_section" },
    };
    mocks.preview.mockResolvedValueOnce({ ...snapshot, sample_profile: "sampled" })
      .mockResolvedValue({ ...snapshot, sample_profile: "expanded",
        evaluation: { ...snapshot.evaluation, paired_count: 5300 },
      });
    const client = new QueryClient();
    render(<QueryClientProvider client={client}><FactorDetailWorkspace name={available.name}
      onSelect={mocks.select} onClose={vi.fn()} onRestoreFocus={vi.fn()} /></QueryClientProvider>);
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "因子评估" }), { button: 0 });
    expect(await screen.findByText(/当前显示代表性样本/)).toBeTruthy();
    expect(screen.getByText("有效配对数").nextElementSibling?.textContent).toBe("192");
    await client.invalidateQueries({ queryKey: ["factor-dynamic-evaluation"] });
    await waitFor(() => {
      expect(screen.queryByText(/当前显示代表性样本/)).toBeNull();
      expect(screen.getByText("有效配对数").nextElementSibling?.textContent).toBe("5,300");
    });
  });

  it("只读展示当前因子的已保存评估", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    const reference = { artifact_hash: "sha256:result", manifest_hash: "sha256:manifest", media_type: "application/json" };
    const run = { run_id: "selected", created_at: "2026-10-01T00:00:00Z", has_result: true,
      factor_evaluation: { factor: available.name, horizon: 5, direction: 1 } };
    mocks.runs.mockResolvedValue({ items: [{ ...run, run_id: "other", factor_evaluation: { factor: "unrelated" } }, run], next_cursor: null });
    mocks.runDetail.mockResolvedValue({ result_reference: reference });
    mocks.runResult.mockResolvedValue({ reference, contract: "wealth-os.factor-evaluation-result/v1", result: {
      contract: "wealth-os.factor-evaluation-result/v1", input: { factor: available.name, parameters: { horizon: 5, direction: 1 } },
      summary: { ic: 0.1, rank_ic: 0.2, icir: 0.4, rank_icir: 0.7, paired_count: 8 }, ic_series: [], group_series: [],
    } });
    detailView(available.name);
    await screen.findByRole("dialog", { name: availableLabel });
    fireEvent.mouseDown(screen.getByRole("tab", { name: "因子评估" }), { button: 0 });
    fireEvent.click(await screen.findByText("查看历史评估归档"));
    expect(await screen.findByText("Rank ICIR", { exact: true })).toBeTruthy();
    expect(screen.getByText("0.7", { exact: true })).toBeTruthy();
    expect(mocks.runResult).toHaveBeenCalledWith("viewer-token", "selected", expect.any(AbortSignal));
  });

  it("打开分类链接时保留没有计算定义的类别及其研究卡片入口", async () => {
    view(<FactorCatalogWorkspace initialQuery={selection("category=F21")} />);
    expect(await screen.findByText("当前分类暂无计算定义")).toBeTruthy();
    expect(screen.getByRole("button", { name: "移除筛选 F21 · 市场状态与风格" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看 1 张研究卡片" }).getAttribute("href")).toBe("/quant/factors/research?code=F21");
    fireEvent.click(screen.getByRole("button", { name: "查看全部因子" }));
    expect(screen.getByRole("link", { name: availableLabel })).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "f07" } });
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    expect(screen.getByRole("link", { name: "REPORT_FACTOR · 报告期因子" })).toBeTruthy();
  });

  it("在同一列表组合搜索和四种筛选，并将条件写入详情返回链接", async () => {
    const query = "category=F07&group=I&q=报告期&status=unsupported&object=stock";
    window.history.replaceState(null, "", `/quant/factors?${query}`);
    view(<FactorCatalogWorkspace initialQuery={selection(query)} />);
    const list = await screen.findByRole("table", { name: "因子列表" });
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(within(list).getAllByRole("row")).toHaveLength(2);
    const link = within(list).getByRole("link", { name: "REPORT_FACTOR · 报告期因子" });
    expect(new URL(link.getAttribute("href")!, window.location.origin).search)
      .toBe(`?${new URLSearchParams(query)}&factor=security.expectation.report_factor`);
    fireEvent.click(screen.getByRole("button", { name: /^筛选/ }));
    expect(screen.getByRole("combobox", { name: "因子大类" }).textContent).toBe("公司基本面");
    expect(screen.getByRole("combobox", { name: "因子类别" }).textContent).toBe("F07 · 盈利预期（1）");
    fireEvent.click(screen.getByRole("button", { name: "移除筛选 公司基本面" }));
    expect(screen.getByRole("combobox", { name: "因子大类" }).textContent).toBe("全部大类");
    expect(new URLSearchParams(window.location.search).get("category")).toBe("F07");
    fireEvent.click(screen.getByRole("button", { name: "清除全部筛选" }));
    expect(window.location.search).toBe(`?${new URLSearchParams({ q: "报告期" })}`);
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "" } });
    expect(within(list).getByRole("link", { name: availableLabel })).toBeTruthy();
  });

  it("读取失败后可以重试目录", async () => {
    mocks.catalog.mockRejectedValueOnce(new Error("连接中断"));
    view(<FactorCatalogWorkspace />);
    expect(await screen.findByRole("alert")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重新读取" }));
    expect(await screen.findByRole("link", { name: availableLabel })).toBeTruthy();
    expect(mocks.catalog).toHaveBeenCalledTimes(2);
  });

  it("展示并搜索 F08 研究用途，在详情保留相同标签", async () => {
    const category = { ...valuation, code: "F08", name: "规模与公司结构" };
    const factor = { ...available, category, name: "log_market_cap" };
    const tagged: OpenApiSchemas["FactorCoverageRead"] = {
      ...bp, code: "LOG_MV", name: "总市值", field: factor.name,
      usage_tags: ["risk", "control"],
    };
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source",
      categories: [category, valuation], research_card_counts: {},
      entries: [
        { category, definition: factor, object_types: ["stock"], coverage: tagged },
        { category: valuation, definition: available, object_types: ["stock"], coverage: bp },
      ],
    });
    const catalog = view(<FactorCatalogWorkspace />);
    fireEvent.click(await screen.findByRole("button", { name: "全部列" }));
    const tags = await screen.findByRole("group", { name: "研究用途" });
    expect(within(tags).getByText("风险暴露")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "样本分层" } });
    expect(screen.getByRole("link", { name: "LOG_MV · 总市值" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    catalog.unmount();

    mocks.detail.mockResolvedValue({ ...detail, factor, coverage: tagged, output_column: factor.name });
    detailView(factor.name);
    expect(await screen.findByRole("heading", { name: "LOG_MV · 总市值" })).toBeTruthy();
    const detailTags = screen.getByRole("group", { name: "研究用途" });
    expect(within(detailTags).getByText("风险暴露")).toBeTruthy();
    expect(within(detailTags).getByText("样本分层")).toBeTruthy();
  });

  it("同一共用因子保留多个对象，可按对象筛选与搜索，并在详情展示基金标准依赖", async () => {
    const category = { ...valuation, code: "F09", name: "动量与趋势" };
    const factor = { ...available, category, name: "total_return_20d" };
    const coverage = { ...bp, code: "MOM_N", name: "多周期动量", field: factor.name };
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source", categories: [category, valuation], research_card_counts: {},
      entries: [
        { category, definition: factor, object_types: ["stock", "etf"], coverage },
        { category: valuation, definition: available, object_types: ["stock"], coverage: bp },
      ],
    });
    const catalog = view(<FactorCatalogWorkspace initialQuery={selection("object=etf")} />);
    const link = await screen.findByRole("link", { name: "MOM_N · 多周期动量" });
    expect(link.getAttribute("href")).toContain("?object=etf&factor=total_return_20d");
    const objects = screen.getByRole("group", { name: "适用对象" });
    expect(within(objects).getByText("股票")).toBeTruthy();
    expect(within(objects).getByText("ETF")).toBeTruthy();
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    catalog.rerender(<QueryClientProvider client={new QueryClient()}><FactorCatalogWorkspace initialQuery={selection("q=ETF")} /></QueryClientProvider>);
    expect(await screen.findByRole("link", { name: "MOM_N · 多周期动量" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    catalog.unmount();

    mocks.detail.mockResolvedValue({ ...detail, factor, coverage, object_types: ["stock", "etf"],
      etf_dependencies: [{ column: "close", sources: ["fund_prices"], frequency: "daily", observation_lag_sessions: 0 }],
    });
    detailView(factor.name);
    const detailObjects = await screen.findByRole("group", { name: "适用对象" });
    expect(within(detailObjects).getByText("股票")).toBeTruthy();
    expect(within(detailObjects).getByText("ETF")).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "数据依赖" }), { button: 0 });
    fireEvent.keyDown(screen.getByRole("combobox", { name: "依赖适用对象" }), { key: "ArrowDown" });
    fireEvent.click(await screen.findByRole("option", { name: "ETF" }));
    expect(within(screen.getByRole("table", { name: "因子依赖" })).getByText("fund_prices")).toBeTruthy();
  });

  it.each([
    ["object=market_board", ["GROUP_RET", "SECTOR_RETENTION"]],
    ["object=industry_board", ["GROUP_RET", "BANK_NII_GROWTH"]],
    ["object=theme_board", ["GROUP_RET"]],
    ["object=custom_board", ["GROUP_RET"]],
    ["object=board", ["GROUP_RET", "BANK_NII_GROWTH", "SECTOR_RETENTION"]],
    ["q=题材板块", ["GROUP_RET"]],
  ])("按 %s 匹配实际的群组输出对象", async (query, codes) => {
    const category = { ...market, code: "F18", name: "群组趋势、广度与分化", group_code: "IV" };
    const row = (code: string, name: string, objects: OpenApiSchemas["FactorCatalogEntryRead"]["object_types"]) => {
      const definition = { ...available, category, name: code.toLowerCase() };
      return { category, definition, coverage: { ...bp, code, name, field: definition.name }, object_types: objects };
    };
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source", categories: [category], research_card_counts: {},
      entries: [
        row("GROUP_RET", "群组收益", ["market_board", "industry_board", "theme_board", "custom_board"]),
        row("BANK_NII_GROWTH", "银行净利息收入增长", ["industry_board"]),
        row("SECTOR_RETENTION", "强势行业留存率", ["market_board"]),
      ],
    });
    view(<FactorCatalogWorkspace initialQuery={selection(query)} />);
    const table = await screen.findByRole("table", { name: "因子列表" });
    const results = within(table).getAllByRole("rowheader");
    expect(results.map((result) => within(result).getByRole("link").getAttribute("aria-label")?.split(" · ")[0])).toEqual(codes);
    const groupResult = results.find((result) => result.textContent === "群组收益");
    if (groupResult) {
      expect(within(groupResult.closest("tr")!).getByRole("group", { name: "适用对象" }).textContent)
        .toBe("市场板块行业板块题材板块自定义板块");
    }
  });

  it.each([
    [{ output_scope: "market" }, "市场整体"],
    [{ output_scope: "industry_market" }, "按固定行业集合汇总"],
    [{ eligible_group_types: ["industry", "index"] }, "按指数成分集合计算"],
  ])("显示市场板块因子的计算口径", async (parameters, basis) => {
    mocks.detail.mockResolvedValue({ ...detail, object_types: ["market_board"], parameters });
    detailView(blocked.name);
    expect(within(await screen.findByRole("group", { name: "适用对象" })).getByText("市场板块")).toBeTruthy();
    expect(screen.getByText(basis, { exact: true })).toBeTruthy();
  });

  it("能按业务代码查找缺少依赖的价值因子，并保留可计算项的详情入口", async () => {
    view(<FactorCatalogWorkspace initialQuery={selection("category=F01")} />);
    const table = await screen.findByRole("table", { name: "因子列表" });
    expect(within(table).getByRole("link", { name: "BP · 账面市值比" }).getAttribute("href"))
      .toBe("/quant/factors?category=F01&factor=security.value.book_to_price");
    expect(within(table).getByRole("link", { name: "VAL_RESIDUAL · 估值回归残差" }).getAttribute("href"))
      .toBe("/quant/factors?category=F01&factor=security.value.fundamental_valuation_residual");
    fireEvent.click(screen.getByRole("button", { name: /^筛选/ }));
    expect(screen.getByRole("combobox", { name: "因子类别" }).textContent).toBe("F01 · 价值估值（3）");
    expect(within(table).getAllByRole("columnheader").map(({ textContent }) => textContent)).toEqual([
      "因子名称", "英文标识", "适用对象", "计算口径", "状态",
    ]);
    fireEvent.click(screen.getByRole("button", { name: "全部列" }));
    expect(within(table).getAllByRole("columnheader").map(({ textContent }) => textContent)).toEqual([
      "因子名称", "英文标识", "类别", "适用对象", "周期", "计算口径", "含义与适用范围", "状态",
    ]);
    expect(within(table).getByText(available.meaning)).toBeTruthy();
    expect(within(table).getAllByText("支持计算")).toHaveLength(2);
    expect(within(table).getByText("不支持", { exact: true })).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "FWD_EP" } });
    expect(within(table).getByText(fwdEp.note)).toBeTruthy();
    fireEvent.click(within(table).getByRole("link", { name: "FWD_EP · 预期盈利收益率" }));
    expect(await screen.findByRole("dialog", { name: "FWD_EP · 预期盈利收益率" })).toBeTruthy();
    expect(mocks.detail).not.toHaveBeenCalled();
    expect(screen.queryByText("没有符合条件的因子")).toBeNull();
  });

  it("按 F02 浏览盈利质量并可通过业务代码定位固定计算口径", async () => {
    view(<FactorCatalogWorkspace initialQuery={selection("category=F02")} />);
    const table = await screen.findByRole("table", { name: "因子列表" });
    expect(screen.getAllByRole("table")).toHaveLength(1);
    expect(within(table).getByRole("link", { name: "RETURN_ON_EQUITY · 披露净资产收益率" })).toBeTruthy();
    expect(within(table).getAllByRole("link", { name: "ROIC · 投入资本回报率" })).toHaveLength(1);
    expect(within(table).getByText("税后经营利润 TTM／平均投入资本")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "core_profit" } });
    expect(within(table).queryByText("ROIC · 投入资本回报率")).toBeNull();
    const link = within(table).getByRole("link", { name: "CORE_PROFIT · 扣非利润占比" });
    expect(new URL(link.getAttribute("href")!, window.location.origin).searchParams.get("factor"))
      .toBe("security.quality.core_profit_share");
    expect(within(table).queryByRole("link", { name: "RETURN_ON_EQUITY · 披露净资产收益率" })).toBeNull();
  });

  it("翻页、跳页并保留目录地址，改变搜索或排序会回到第一页", async () => {
    window.history.replaceState(null, "", "/quant/factors?category=F01&size=10&page=2");
    const entries = Array.from({ length: 27 }, (_, index) => {
      const code = `P${String(index + 1).padStart(2, "0")}`;
      const definition = { ...available, name: `factor_${code.toLowerCase()}` };
      return {
        category: valuation, definition,
        object_types: ["stock"],
        coverage: { ...bp, code, name: `估值样本 ${code}`, field: definition.name },
      };
    });
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source", categories: [valuation],
      entries, research_card_counts: {},
    });
    view(<FactorCatalogWorkspace initialQuery={selection(window.location.search)} />);
    const pager = await screen.findByRole("navigation", { name: "因子列表分页" });
    expect(within(pager).getByRole("status").textContent).toContain("11–20 / 27");
    const table = within(screen.getByRole("table", { name: "因子列表" }));
    const linked = table.getByRole("link", { name: /P11 ·/ }).getAttribute("href")!;
    expect(new URL(linked, window.location.origin).search)
      .toBe("?category=F01&page=2&size=10&factor=factor_p11");
    fireEvent.change(within(pager).getByLabelText("跳转到页码"), { target: { value: "3" } });
    fireEvent.click(within(pager).getByRole("button", { name: "跳转" }));
    expect(within(pager).getByRole("status").textContent).toContain("21–27 / 27");
    fireEvent.click(table.getByRole("button", { name: "英文标识" }));
    expect(table.getByRole("columnheader", { name: "英文标识" }).getAttribute("aria-sort")).toBe("ascending");
    expect(within(pager).getByRole("status").textContent).toContain("1–10 / 27");
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "估值 ｐ２２" } });
    expect(table.getByRole("link", { name: /P22 ·/ })).toBeTruthy();
    expect(table.getAllByRole("row")).toHaveLength(2);
    expect(new URLSearchParams(window.location.search).get("q")).toBe("估值 ｐ２２");
  });

  it("从筛选结果打开模态框，关闭后保留目录状态并还原焦点", async () => {
    window.history.replaceState(null, "", "/quant/factors?category=F01&q=账面");
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    view(<FactorCatalogWorkspace initialQuery={selection(window.location.search)} />);
    const link = await screen.findByRole("link", { name: availableLabel });
    fireEvent.click(link);
    const dialog = await screen.findByRole("dialog", { name: availableLabel });
    expect(new URLSearchParams(window.location.search).get("factor")).toBe("security.value.book_to_price");
    fireEvent.click(within(dialog).getByRole("button", { name: "关闭" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByRole<HTMLInputElement>("searchbox", { name: "搜索因子" }).value).toBe("账面");
    expect(document.activeElement).toBe(link);
  });

  it("在旧分类搜索归并代码后定位首选因子，并可打开历史定义", async () => {
    const historical = {
      previous: "legacy_valuation_ratio",
      preferred: available.name,
      reason: "同一输入的方向变体。",
      previous_category: quality,
      previous_code: "LEGACY_VALUE",
      previous_label: "旧估值比例",
    };
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source", categories: [valuation, quality],
      research_card_counts: {},
      entries: [
        { category: valuation, definition: available, object_types: ["stock"], coverage: bp, consolidated: [historical] },
        { category: quality, definition: { ...blocked, category: quality }, object_types: ["stock"], coverage: report },
      ],
    });
    const catalog = view(<FactorCatalogWorkspace initialQuery={selection("category=F02")} />);
    const search = await screen.findByRole("searchbox", { name: "搜索因子" });
    fireEvent.change(search, { target: { value: "LEGACY_VALUE" } });
    expect(screen.getByRole("link", { name: availableLabel })).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "查看 BP 已归并口径" }));
    const previous = screen.getByRole("link", { name: "LEGACY_VALUE · 旧估值比例" });
    expect(previous.getAttribute("href")).toContain("factor=legacy_valuation_ratio");
    catalog.unmount();

    mocks.detail.mockResolvedValue({ ...detail, consolidation: historical });
    detailView(historical.previous);
    fireEvent.click(await screen.findByRole("button", { name: "查看首选因子" }));
    expect(mocks.select).toHaveBeenCalledWith("book_to_price");
  });

  it("披露口径与基于报表计算的口径使用同一详情结构", async () => {
    const sections = [];
    for (const coverage of [disclosedRoe, roic]) {
      const factor = { ...available, category: quality, name: coverage.field };
      mocks.detail.mockResolvedValueOnce({
        ...detail, factor, coverage, output_column: factor.name,
      });
      const page = detailView(factor.name);
      expect(await screen.findByRole("heading", { name: `${coverage.code} · ${coverage.name}` })).toBeTruthy();
      expect(screen.getByText(coverage.formula)).toBeTruthy();
      expect(screen.getByText("支持计算")).toBeTruthy();
      expect(screen.getByRole("tab", { name: "数据依赖" })).toBeTruthy();
      expect(screen.getByRole("tab", { name: "因子评估" })).toBeTruthy();
      sections.push(screen.getAllByRole("heading").slice(1).map(({ textContent }) => textContent));
      page.unmount();
    }
    expect(sections[0]).toEqual(sections[1]);
  });

  it("详情沿用目录业务名称和公式", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    detailView(available.name);
    expect(await screen.findByRole("heading", { name: availableLabel })).toBeTruthy();
    expect(screen.getByText(bp.formula)).toBeTruthy();
    expect(screen.queryByText("源码环境")).toBeNull();
    expect(screen.queryByText("定义摘要")).toBeNull();
  });
});
