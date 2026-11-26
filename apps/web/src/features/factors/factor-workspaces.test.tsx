import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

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

const available = {
  name: "book_to_price",
  description: "市净率倒数。",
  definition_hash: "sha256:book-to-price",
  availability_reason: null,
};
const blocked = {
  name: "report_factor",
  description: "报告期测试定义。",
  definition_hash: "sha256:report-factor",
  availability_reason: "报告期特征尚未声明按披露时间展开的规则。",
};
const detail: OpenApiSchemas["FactorDetailRead"] = {
  source_identity: "sha256:source",
  factor: blocked,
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
    mocks.catalog.mockResolvedValue({ source_identity: "sha256:source", items: [available, blocked] });
    mocks.detail.mockResolvedValue(detail);
    mocks.configurations.mockResolvedValue({ items: [], next_cursor: null });
  });

  it("按真实定义搜索并在空结果后恢复", async () => {
    view(<FactorCatalogWorkspace />);
    expect((await screen.findByRole("link", { name: available.name })).getAttribute("href")).toBe("/quant/factors/book_to_price");
    fireEvent.change(screen.getByLabelText("搜索因子"), { target: { value: "报告期" } });
    expect(screen.queryByRole("link", { name: available.name })).toBeNull();
    expect(screen.getByText(blocked.availability_reason)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("搜索因子"), { target: { value: "未匹配" } });
    expect(await screen.findByText("没有符合条件的因子")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.getByRole("link", { name: available.name })).toBeTruthy();
  });

  it("展示受限原因、报告期依赖和未声明单位", async () => {
    view(<FactorDetailWorkspace name={blocked.name} />);
    expect(await screen.findByRole("heading", { name: blocked.name })).toBeTruthy();
    expect(screen.getByText(blocked.availability_reason)).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "因子依赖" })).getByText("报告期")).toBeTruthy();
    expect(within(screen.getByRole("table", { name: "因子输出字段" })).getByText("未声明")).toBeTruthy();
    expect(screen.getByText('"declared_input"')).toBeTruthy();
  });

  it("读取失败后可以重试目录", async () => {
    mocks.catalog.mockRejectedValueOnce(new Error("连接中断"));
    view(<FactorCatalogWorkspace />);
    expect(await screen.findByRole("alert")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重新读取" }));
    expect(await screen.findByRole("link", { name: available.name })).toBeTruthy();
    expect(mocks.catalog).toHaveBeenCalledTimes(2);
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
