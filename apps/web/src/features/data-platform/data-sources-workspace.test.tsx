import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataSourceDetailWorkspace } from "@/features/data-platform/data-source-detail-workspace";
import { DataSourcesWorkspace } from "@/features/data-platform/data-sources-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type {
  DataSourceCatalogRead,
  DataSourceStreamCatalogRead,
} from "@/types/data-platform";

const notify = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/sources",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify }),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => {
  notify.mockReset();
});

describe("DM-33B 数据来源目录与详情", () => {
  it("展示 Source 目录，并明确来源角色不属于全局连接配置", async () => {
    useClient({
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    expect(
      (await screen.findByRole("link", { name: "Tushare 生产源" })).getAttribute("href"),
    ).toBe(`/data/sources/${sourceCatalog.source.id}`);
    expect(screen.getByText(/不在全局声明 primary、fallback 或 cross-check 角色/)).toBeTruthy();
    expect(screen.getByRole("cell", { name: "已配置" })).toBeTruthy();
  });

  it("展示 Stream、额度与依赖资产，但绝不回显凭证引用", async () => {
    useDetailClient(sourceCatalog, [sourceStream]);

    renderWithQuery(<DataSourceDetailWorkspace sourceId={sourceCatalog.source.id} />);

    expect(await screen.findByText("cn_a_daily_bars")).toBeTruthy();
    expect(screen.getByText(/系统只返回是否配置，不返回 token 或 vault path/)).toBeTruthy();
    const credential = screen.getByLabelText("新的 vault 凭证引用");
    expect((credential as HTMLInputElement).value).toBe("");
    expect(credential.getAttribute("type")).toBe("password");
    expect(screen.queryByDisplayValue("vault://production/tushare")).toBeNull();
  });

  it("严格按后端 allowed_actions 禁用更新、凭证与健康检查", async () => {
    useDetailClient(
      {
        ...sourceCatalog,
        allowed_actions: ["view", "view_streams"],
      },
      [sourceStream],
    );

    renderWithQuery(<DataSourceDetailWorkspace sourceId={sourceCatalog.source.id} />);

    expect((await screen.findByLabelText("名称") as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByLabelText("新的 vault 凭证引用") as HTMLInputElement).disabled).toBe(
      true,
    );
    expect((screen.getByRole("button", { name: "保存配置" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(
      (screen.getByRole("button", { name: "执行健康检查" }) as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("保留空凭证时只提交非敏感配置，并提供成功恢复反馈", async () => {
    const updateSource = vi.fn().mockResolvedValue(sourceCatalog);
    const runSourceHealthCheck = vi.fn().mockResolvedValue({
      results: [
        {
          checked_at: "2026-07-30T06:10:00Z",
          error_category: null,
          error_code: null,
          id: "44444444-4444-4444-8444-444444444444",
          kind: "connectivity",
          latency_ms: 35,
          observed_schema_hash: "wire-schema",
          quota_summary: { remaining: 900 },
          source_id: sourceCatalog.source.id,
          source_stream_id: sourceStream.source_stream.id,
          status: "healthy",
        },
      ],
      source_id: sourceCatalog.source.id,
    });
    useDetailClient(sourceCatalog, [sourceStream], {
      runSourceHealthCheck,
      updateSource,
    });

    renderWithQuery(<DataSourceDetailWorkspace sourceId={sourceCatalog.source.id} />);

    fireEvent.change(await screen.findByLabelText("名称"), {
      target: { value: "Tushare 主生产连接" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    await waitFor(() => expect(updateSource).toHaveBeenCalledOnce());
    expect(updateSource.mock.calls[0][1]).toMatchObject({
      config: { endpoint: "https://api.tushare.pro" },
      expected_lock_version: 3,
      name: "Tushare 主生产连接",
      quota_policy: { daily_limit: 1000 },
    });
    expect(updateSource.mock.calls[0][1]).not.toHaveProperty("credential_ref");
    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({ message: expect.stringContaining("配置已保存") }),
    );

    fireEvent.click(screen.getByRole("button", { name: "执行健康检查" }));
    await waitFor(() => expect(runSourceHealthCheck).toHaveBeenCalledOnce());
    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({ message: expect.stringContaining("1 条检查证据") }),
    );
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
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

function useDetailClient(
  source: DataSourceCatalogRead,
  streams: DataSourceStreamCatalogRead[],
  methods: Partial<DataPlatformClient> = {},
) {
  useClient({
    getSource: vi.fn().mockResolvedValue(source),
    listSourceStreams: vi.fn().mockResolvedValue(streams),
    ...methods,
  });
}

const sourceCatalog: DataSourceCatalogRead = {
  allowed_actions: ["view", "view_streams", "update", "health_check", "update_credentials"],
  source: {
    compliance_policy: {},
    config: { endpoint: "https://api.tushare.pro" },
    connector_code: "tushare",
    connector_revision: 2,
    created_by: "catalog-admin",
    credential_configured: true,
    enabled: true,
    environment: "production",
    health_status: "healthy",
    id: "11111111-1111-4111-8111-111111111111",
    last_checked_at: "2026-07-30T06:00:00Z",
    lock_version: 3,
    name: "Tushare 生产源",
    quota_policy: { daily_limit: 1000 },
    source_key: "tushare-production",
    updated_by: "catalog-admin",
  },
};

const sourceStream: DataSourceStreamCatalogRead = {
  allowed_actions: ["view", "configure", "health_check"],
  dependent_asset_keys: ["cn_a_daily_bars"],
  source_stream: {
    coverage_constraints: { market: "CN" },
    enabled: true,
    health_status: "healthy",
    id: "22222222-2222-4222-8222-222222222222",
    last_schema_probe_at: "2026-07-30T06:05:00Z",
    lock_version: 2,
    permission_evidence: { tier: "pro" },
    rate_limit_override: { requests_per_minute: 120 },
    source_id: sourceCatalog.source.id,
    stream_definition_id: "33333333-3333-4333-8333-333333333333",
    stream_key: "equity_daily_bar",
    stream_revision: 1,
    timeout_override: { seconds: 30 },
  },
};
