import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataAssetDetailWorkspace } from "@/features/data-platform/data-asset-detail-workspace";
import { DataAssetsWorkspace } from "@/features/data-platform/data-assets-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import {
  DataPlatformApiError,
  type DataPlatformClient,
} from "@/lib/api/data-platform";
import type {
  DataAssetDetailRead,
  DataAssetPageRead,
  DataContractRead,
  MaterializationDefinitionRead,
} from "@/types/data-platform";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/assets",
  useRouter: () => ({ replace }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => {
  replace.mockReset();
});

describe("DM-33A 数据资产目录与详情", () => {
  it("展示资产目录并将详情链接固定到 asset key", async () => {
    const listAssets = vi.fn().mockResolvedValue(assetPage);
    useClient({ listAssets });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findByText("中国 A 股日 K")).toBeTruthy();
    expect(screen.getByText("market / fact")).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "中国 A 股日 K" }).getAttribute("href"),
    ).toBe("/data/assets/cn_a_daily_bars");
    expect(screen.getByText(/健康与用途适用性在详情中分别评估/)).toBeTruthy();
  });

  it("为空目录提供真实恢复动作", async () => {
    useClient({
      listAssets: vi.fn().mockResolvedValue({
        items: [],
        next_cursor: null,
        total: 0,
      } satisfies DataAssetPageRead),
    });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findByText("没有匹配的数据资产")).toBeTruthy();
    expect(screen.getByRole("button", { name: "重新检查目录" })).toBeTruthy();
  });

  it("将权限错误展示为权限状态而不是通用失败", async () => {
    useClient({
      listAssets: vi.fn().mockRejectedValue(
        new DataPlatformApiError({
          code: "permission_denied",
          message: "forbidden",
          status: 403,
        }),
      ),
    });

    renderWithQuery(<DataAssetsWorkspace />);

    expect(await screen.findByText("权限不足")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "重新加载" })).toBeNull();
  });

  it("分开展示 health 与 fitness，并按需加载契约和物化定义", async () => {
    const listAssetContracts = vi.fn().mockResolvedValue({
      items: [contract],
      next_cursor: null,
      total: 1,
    });
    const listAssetMaterializationDefinitions = vi.fn().mockResolvedValue({
      items: [materialization],
      next_cursor: null,
      total: 1,
    });
    useClient({
      getAsset: vi.fn().mockResolvedValue(assetDetail),
      listAssetContracts,
      listAssetMaterializationDefinitions,
    });

    renderWithQuery(<DataAssetDetailWorkspace assetKey="cn_a_daily_bars" />);

    expect(await screen.findByRole("heading", { name: "目录健康" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "上下文适用性" })).toBeTruthy();
    expect(screen.getByText(/尚未评估/)).toBeTruthy();
    expect(listAssetContracts).not.toHaveBeenCalled();
    expect(listAssetMaterializationDefinitions).not.toHaveBeenCalled();

    fireEvent.mouseDown(screen.getByRole("tab", { name: "契约" }), {
      button: 0,
      ctrlKey: false,
    });
    expect(await screen.findByRole("cell", { name: "v1" })).toBeTruthy();
    expect(listAssetContracts).toHaveBeenCalledOnce();

    fireEvent.mouseDown(screen.getByRole("tab", { name: "物化定义" }), {
      button: 0,
      ctrlKey: false,
    });
    expect(await screen.findByText("tushare_daily")).toBeTruthy();
    expect(listAssetMaterializationDefinitions).toHaveBeenCalledOnce();
    await waitFor(() => {
      expect(screen.getByText(/实际执行结果在 Run 中查看/)).toBeTruthy();
    });
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>,
  );
}

function useClient(methods: Partial<DataPlatformClient>) {
  mockedUseDataPlatformClient.mockReturnValue({
    client: methods as DataPlatformClient,
    isAuthenticated: true,
  });
}

const assetPage: DataAssetPageRead = {
  items: [
    {
      allowed_actions: ["create_run"],
      asset_key: "cn_a_daily_bars",
      asset_kind: "fact",
      classification: "market_data",
      created_at: "2026-07-30T06:00:00Z",
      description: "中国 A 股未复权日线行情。",
      domain: "market",
      id: "11111111-1111-4111-8111-111111111111",
      lifecycle_status: "active",
      name: "中国 A 股日 K",
      owner: "data-platform",
      visibility: "internal",
    },
  ],
  next_cursor: null,
  total: 1,
};

const contract: DataContractRead = {
  access_policy: {},
  compatibility: null,
  contract_constraints: {},
  created_at: "2026-07-30T06:00:00Z",
  created_by: "catalog",
  currency_semantics: { currency: "CNY" },
  data_asset_id: assetPage.items[0].id,
  default_quality_policy_version_id: null,
  definition_hash: "definition-hash",
  effective_time_field: "trade_date",
  entity_keys: ["instrument_id"],
  frequency: "daily",
  freshness_policy: {},
  grain: { unit: "instrument-day" },
  id: "22222222-2222-4222-8222-222222222222",
  ingested_time_field: "ingested_at",
  known_time_field: "known_at",
  lifecycle_status: "active",
  normalization_semantics: { price: "raw" },
  partition_spec: { fields: ["trade_date"] },
  preview_policy: {},
  primary_key: ["instrument_id", "trade_date"],
  published_at: "2026-07-30T06:00:00Z",
  retention_policy: {},
  schema_definition: { fields: [{ name: "instrument_id", type: "uuid" }] },
  schema_hash: "schema-hash",
  sort_spec: {},
  storage_policy: {},
  timezone: "Asia/Shanghai",
  version: 1,
};

const materialization: MaterializationDefinitionRead = {
  activated_at: "2026-07-30T06:00:00Z",
  asset_check_codes: ["daily_bars_not_null"],
  code: "tushare_daily",
  code_hash: "code-hash",
  created_at: "2026-07-30T06:00:00Z",
  created_by: "catalog",
  data_contract_id: contract.id,
  default_parameters: {},
  definition_hash: "materialization-hash",
  deterministic: true,
  id: "33333333-3333-4333-8333-333333333333",
  inputs: [
    {
      allow_empty: false,
      completeness_rule: {},
      input_kind: "source_stream",
      input_name: "daily",
      join_role: "primary",
      request_mapping: {},
      required: true,
      required_schema_hash: "wire-schema-hash",
      selection_policy: {},
      sequence: 1,
      stream_capability_code: "daily",
      upstream_asset_key: null,
    },
  ],
  lifecycle_status: "active",
  materialization_kind: "source",
  output_schema_hash: "schema-hash",
  parameter_schema: {},
  partition_planner_ref: "daily_range",
  resource_policy: {},
  transform_ref: "cn_a_daily_bars.tushare",
  transform_version: 1,
  version: 1,
};

const assetDetail: DataAssetDetailRead = {
  active_contract: contract,
  active_materialization_definitions: [materialization],
  asset: assetPage.items[0],
  default_fitness: null,
  default_fitness_context: null,
  health: {
    evaluated_context: null,
    facets: [
      {
        code: "contract",
        status: "healthy",
        summary: "存在 active contract。",
      },
      {
        code: "release",
        status: "degraded",
        summary: "尚无 production release。",
      },
    ],
    status: "degraded",
  },
};
