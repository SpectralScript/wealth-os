import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { parseFactorCatalogQuery } from "./factor-catalog-query";
import { FactorCatalogWorkspace } from "./factor-catalog-workspace";
import { FactorDatasetWorkspace } from "./factor-dataset-workspace";
import { FactorDetailWorkspace } from "./factor-detail-workspace";

const mocks = vi.hoisted(() => ({ catalog: vi.fn(), detail: vi.fn(), configurations: vi.fn() }));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "viewer-token", user: { id: "viewer", roles: ["viewer"] } }),
}));
vi.mock("@/lib/api/factor-catalog", () => ({
  fetchFactorCatalog: mocks.catalog, fetchFactorDetail: mocks.detail,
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
  output_column: "report_factor",
  version: 1,
  calculation_id: "identity",
  evaluation_frequency: null,
  parameters: { field: "declared_input" },
  dependencies: [{ column: "declared_input", sources: ["fundamental_metrics"], frequency: "report", observation_lag_sessions: 0 }],
  dependency_reason: null,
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

function view(element: ReactNode) {
  return render(<QueryClientProvider client={new QueryClient()}>{element}</QueryClientProvider>);
}

describe("因子目录和详情", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source", items: [available, blocked],
      categories: [valuation, quality, earnings, market], research_card_counts: { F21: 1 },
      entries: [
        { category: valuation, definition: available, coverage: bp },
        { category: valuation, definition: null, coverage: fwdEp },
        { category: valuation, definition: { ...available, name: residual.field, meaning: null, availability_reason: "须先生成固定截面。" }, coverage: residual },
        { category: quality, definition: { ...available, category: quality, name: roic.field }, coverage: roic },
        { category: quality, definition: { ...available, category: quality, name: core.field }, coverage: core },
        { category: quality, definition: { ...available, category: quality, name: disclosedRoe.field }, coverage: disclosedRoe },
        { category: earnings, definition: blocked, coverage: report },
      ] satisfies OpenApiSchemas["FactorCatalogEntryRead"][],
      valuation_factors: [bp, fwdEp, residual], quality_factors: [roic, core],
    });
    mocks.detail.mockResolvedValue(detail);
    mocks.configurations.mockResolvedValue({ items: [], next_cursor: null });
  });

  afterEach(() => window.history.replaceState(null, "", "/"));

  it("按真实定义搜索并在空结果后恢复", async () => {
    view(<FactorCatalogWorkspace />);
    expect((await screen.findByRole("link", { name: availableLabel })).getAttribute("href")).toBe("/quant/factors/book_to_price");
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "报告期" } });
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    expect(screen.getByText(blocked.availability_reason)).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "未匹配" } });
    expect(await screen.findByText("没有符合条件的因子")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.getByRole("link", { name: availableLabel })).toBeTruthy();
  });

  it("展示受限原因、报告期依赖和未声明单位", async () => {
    view(<FactorDetailWorkspace name={blocked.name} />);
    expect(await screen.findByRole("heading", { name: "REPORT_FACTOR · 报告期因子" })).toBeTruthy();
    expect(await screen.findByText(blocked.availability_reason)).toBeTruthy();
    expect(screen.getByRole("link", { name: "返回因子目录" }).getAttribute("href")).toBe("/quant/factors?category=F07");
    expect(within(screen.getByRole("table", { name: "因子依赖" })).getByText("报告期")).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "因子输出字段" })).getByText("未声明")).toBeTruthy();
    expect(screen.getByText('"declared_input"')).toBeTruthy();
  });

  it("打开分类链接时保留没有计算定义的类别及其研究卡片入口", async () => {
    view(<FactorCatalogWorkspace initialQuery={selection("category=F21")} />);
    expect(await screen.findByText("当前分类暂无计算定义")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "市场与宏观环境" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("link", { name: "查看 1 张研究卡片" }).getAttribute("href")).toBe("/quant/factors/research?code=F21");
    fireEvent.click(screen.getByRole("button", { name: "查看全部因子" }));
    expect(screen.getByRole("link", { name: availableLabel })).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "f07" } });
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    expect(screen.getByRole("link", { name: "REPORT_FACTOR · 报告期因子" })).toBeTruthy();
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
      source_identity: "sha256:source", items: [factor, available],
      categories: [category, valuation], research_card_counts: {},
      entries: [
        { category, definition: factor, coverage: tagged },
        { category: valuation, definition: available, coverage: bp },
      ],
      valuation_factors: [bp], quality_factors: [],
    });
    const catalog = view(<FactorCatalogWorkspace />);
    const tags = await screen.findByRole("group", { name: "研究用途" });
    expect(within(tags).getByText("风险暴露")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "样本分层" } });
    expect(screen.getByRole("link", { name: "LOG_MV · 总市值" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: availableLabel })).toBeNull();
    catalog.unmount();

    mocks.detail.mockResolvedValue({ ...detail, factor, coverage: tagged, output_column: factor.name });
    view(<FactorDetailWorkspace name={factor.name} />);
    expect(await screen.findByRole("heading", { name: "LOG_MV · 总市值" })).toBeTruthy();
    const detailTags = screen.getByRole("group", { name: "研究用途" });
    expect(within(detailTags).getByText("风险暴露")).toBeTruthy();
    expect(within(detailTags).getByText("样本分层")).toBeTruthy();
  });

  it("能按业务代码查找缺少依赖的价值因子，并保留可计算项的详情入口", async () => {
    view(<FactorCatalogWorkspace initialQuery={selection("category=F01")} />);
    const table = await screen.findByRole("table", { name: "因子列表" });
    expect(within(table).getByRole("link", { name: "BP · 账面市值比" }).getAttribute("href"))
      .toBe("/quant/factors/book_to_price");
    expect(within(table).getByRole("link", { name: "VAL_RESIDUAL · 估值回归残差" }).getAttribute("href"))
      .toBe("/quant/factors/fundamental_valuation_residual");
    fireEvent.click(screen.getByRole("button", { name: /^筛选/ }));
    expect(screen.getByRole("combobox", { name: "因子类别" }).textContent).toBe("F01 · 价值估值（3）");
    expect(within(table).getAllByRole("columnheader").map(({ textContent }) => textContent)).toEqual([
      "因子名称", "英文标识", "类别", "计算口径", "含义与适用范围", "状态",
    ]);
    expect(within(table).getByText(available.meaning)).toBeTruthy();
    expect(within(table).getByText("固定版本计算")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "搜索因子" }), { target: { value: "FWD_EP" } });
    expect(within(table).getByText("缺少依赖数据")).toBeTruthy();
    expect(within(table).queryByRole("link")).toBeNull();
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
    expect(new URL(link.getAttribute("href")!, window.location.origin).pathname)
      .toBe("/quant/factors/core_profit_share_annual");
    expect(within(table).queryByRole("link", { name: "RETURN_ON_EQUITY · 披露净资产收益率" })).toBeNull();
  });

  it("翻页、跳页并保留目录地址，改变搜索或排序会回到第一页", async () => {
    window.history.replaceState(null, "", "/quant/factors?category=F01&size=10&page=2");
    const entries = Array.from({ length: 27 }, (_, index) => {
      const code = `P${String(index + 1).padStart(2, "0")}`;
      const definition = { ...available, name: `factor_${code.toLowerCase()}` };
      return {
        category: valuation, definition,
        coverage: { ...bp, code, name: `估值样本 ${code}`, field: definition.name },
      };
    });
    mocks.catalog.mockResolvedValue({
      source_identity: "sha256:source", items: [], categories: [valuation],
      entries, research_card_counts: {}, valuation_factors: [], quality_factors: [],
    });
    view(<FactorCatalogWorkspace initialQuery={selection(window.location.search)} />);
    const pager = await screen.findByRole("navigation", { name: "因子列表分页" });
    expect(within(pager).getByRole("status").textContent).toContain("11–20 / 27");
    const table = within(screen.getByRole("table", { name: "因子列表" }));
    const linked = table.getByRole("link", { name: /P11 ·/ }).getAttribute("href")!;
    expect(new URL(linked, window.location.origin).searchParams.get("catalog"))
      .toBe("category=F01&page=2&size=10");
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

  it("详情可返回带有筛选及页码的目录链接", async () => {
    view(<FactorDetailWorkspace name={blocked.name} catalogQuery="category=F07&q=EPS&page=2" />);
    expect((await screen.findByRole("link", { name: "返回因子目录" })).getAttribute("href"))
      .toBe("/quant/factors?category=F07&q=EPS&page=2");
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
      source_identity: "sha256:source", items: [available], categories: [valuation, quality],
      research_card_counts: {}, valuation_factors: [bp], quality_factors: [],
      entries: [
        { category: valuation, definition: available, coverage: bp, consolidated: [historical] },
        { category: quality, definition: { ...blocked, category: quality }, coverage: report },
      ],
    });
    const catalog = view(<FactorCatalogWorkspace initialQuery={selection("category=F02")} />);
    const search = await screen.findByRole("searchbox", { name: "搜索因子" });
    fireEvent.change(search, { target: { value: "LEGACY_VALUE" } });
    expect(screen.getByRole("link", { name: availableLabel })).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "查看 BP 已归并口径" }));
    const previous = screen.getByRole("link", { name: "LEGACY_VALUE · 旧估值比例" });
    expect(previous.getAttribute("href")).toContain("/quant/factors/legacy_valuation_ratio");
    catalog.unmount();

    mocks.detail.mockResolvedValue({ ...detail, consolidation: historical });
    view(<FactorDetailWorkspace name={historical.previous} />);
    expect((await screen.findByRole("link", { name: "查看首选因子" })).getAttribute("href"))
      .toBe("/quant/factors/book_to_price");
  });

  it("披露口径与基于报表计算的口径使用同一详情结构", async () => {
    const sections = [];
    for (const coverage of [disclosedRoe, roic]) {
      const factor = { ...available, category: quality, name: coverage.field };
      mocks.detail.mockResolvedValueOnce({
        ...detail, factor, coverage, evaluation_frequency: "daily", output_column: factor.name,
      });
      const page = view(<FactorDetailWorkspace name={factor.name} />);
      expect(await screen.findByRole("heading", { level: 1, name: `${coverage.code} · ${coverage.name}` })).toBeTruthy();
      expect(screen.getByText(coverage.formula)).toBeTruthy();
      expect(screen.getByText("支持自动评估")).toBeTruthy();
      expect(screen.getByText("计算标识")).toBeTruthy();
      expect(screen.getByRole("table", { name: "因子依赖" })).toBeTruthy();
      sections.push(screen.getAllByRole("heading").slice(1).map(({ textContent }) => textContent));
      page.unmount();
    }
    expect(sections[0]).toEqual(sections[1]);
  });

  it("详情沿用目录业务名称和公式并保留计算标识", async () => {
    mocks.detail.mockResolvedValue({ ...detail, factor: available, coverage: bp });
    view(<FactorDetailWorkspace name={available.name} />);
    expect(await screen.findByRole("heading", { name: availableLabel })).toBeTruthy();
    expect(screen.getByText(bp.formula)).toBeTruthy();
    expect(screen.getByText("计算标识")).toBeTruthy();
    expect(screen.getByText(available.name)).toBeTruthy();
    expect(screen.getByRole("link", { name: "返回因子目录" }).getAttribute("href")).toBe("/quant/factors?category=F01");
  });
});

it("返回因子详情会刷新仍在全局缓存期内的配置列表", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000 } } });
  const key = ["factor-evaluation-configurations", "viewer"];
  const empty = { items: [], next_cursor: null };
  const updated = { items: [{ id: "fresh", name: "刚冻结的配置", configuration_hash: "sha256:fresh" }], next_cursor: null };
  client.setQueryData(key, { pages: [empty], pageParams: [null] });
  mocks.configurations.mockResolvedValueOnce(updated);
  render(<QueryClientProvider client={client}><FactorDatasetWorkspace factor="book_to_price" /></QueryClientProvider>);
  await waitFor(() => expect(client.getQueryData(key)).toMatchObject({ pages: [updated] }));
  await waitFor(() => expect(screen.getByRole<HTMLButtonElement>("combobox", { name: "冻结输入配置" }).disabled).toBe(false));
});
