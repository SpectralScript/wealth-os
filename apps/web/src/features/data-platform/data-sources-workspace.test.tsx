import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataSourcesWorkspace } from "@/features/data-platform/data-sources-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type {
  DataSourceCatalogRead,
  SourceConnectorApiCatalogRead,
  SourceConnectorRead,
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

beforeEach(() => notify.mockReset());

describe("外部数据源配置工作区", () => {
  it("按固定连接器展示待配置、已禁用和已启用状态", async () => {
    useClient();
    renderWithQuery(<DataSourcesWorkspace />);

    expect(screen.getByText("WealthOS 管配置，WealthQuant 管数据")).toBeTruthy();
    expect(screen.getByText(/已有 WealthQuant Snapshot 不受影响/)).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "数据工作流" })).toBeNull();
    const navigation = await screen.findByRole("navigation", { name: "数据源列表" });
    expect(within(navigation).getByText("待配置")).toBeTruthy();
    expect(within(navigation).getByText("已启用")).toBeTruthy();
    expect(screen.queryByText(/添加数据源|删除数据源/)).toBeNull();
  });

  it("配置未配置的连接器时默认保持禁用", async () => {
    const configured = akshareSourceCatalog(false);
    const configureSource = vi.fn().mockResolvedValue(configured);
    useClient({ configureSource });
    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "配置" }));
    expect(screen.getByRole("heading", { name: "配置 AKShare" })).toBeTruthy();
    expect(screen.getByText(/连接测试由 WealthQuant 来源适配器执行/)).toBeTruthy();
    expect(screen.queryByText(/只有启用的数据源才会被标准数据使用/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    await waitFor(() => expect(configureSource).toHaveBeenCalledOnce());
    expect(configureSource).toHaveBeenCalledWith(
      "akshare",
      expect.objectContaining({
        credential_ref: "vault://public/akshare",
        enabled: false,
        expected_lock_version: null,
      }),
    );
  });

  it("已配置数据源可以启用和禁用", async () => {
    const setSourceEnabled = vi.fn().mockResolvedValue({
      ...sourceCatalog,
      source: { ...sourceCatalog.source, enabled: false, lock_version: 4 },
    });
    useClient({ setSourceEnabled });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();

    fireEvent.click(screen.getByRole("button", { name: "禁用" }));
    await waitFor(() => expect(setSourceEnabled).toHaveBeenCalledOnce());
    expect(setSourceEnabled).toHaveBeenCalledWith(sourceCatalog.source.id, {
      enabled: false,
      expected_lock_version: 3,
    });
  });

  it("禁用的数据源不能手动测试连接", async () => {
    useClient({
      listSources: vi.fn().mockResolvedValue({
        items: [{ ...sourceCatalog, source: { ...sourceCatalog.source, enabled: false } }],
        next_cursor: null,
        total: 1,
      }),
    });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();

    expect((screen.getByRole("button", { name: "测试连接" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(screen.getByRole("button", { name: "启用" })).toBeTruthy();
  });

  it("启用的数据源可以执行健康检查", async () => {
    const runSourceHealthCheck = vi.fn().mockResolvedValue({
      results: [],
      source_id: sourceCatalog.source.id,
    });
    useClient({ runSourceHealthCheck });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();

    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));
    await waitFor(() => expect(runSourceHealthCheck).toHaveBeenCalledWith(sourceCatalog.source.id, {}));
  });
});

async function selectTushare() {
  const navigation = await screen.findByRole("navigation", { name: "数据源列表" });
  fireEvent.click(within(navigation).getByRole("button", { name: /TuShare/ }));
  await screen.findByRole("heading", { name: "TuShare" });
}

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
  });
  return render(<QueryClientProvider client={queryClient}>{children}</QueryClientProvider>);
}

function useClient(methods: Partial<DataPlatformClient> = {}) {
  mockedUseDataPlatformClient.mockReturnValue({
    client: {
      getSourceConnectorApis: vi.fn().mockResolvedValue(tushareApiCatalog),
      listSourceConnectors: vi.fn().mockResolvedValue(sourceConnectors),
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
      ...methods,
    } as DataPlatformClient,
    isAuthenticated: true,
  });
}

function akshareSourceCatalog(enabled: boolean): DataSourceCatalogRead {
  return {
    ...sourceCatalog,
    source: {
      ...sourceCatalog.source,
      connector_code: "akshare",
      connector_revision: 1,
      enabled,
      id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      lock_version: 1,
      name: "AKShare 配置",
      source_key: "akshare",
    },
  };
}

const sourceCatalog: DataSourceCatalogRead = {
  allowed_actions: ["view", "view_streams", "configure", "disable", "health_check"],
  source: {
    compliance_policy: {},
    config: { timeout_seconds: 30 },
    connector_code: "tushare",
    connector_revision: 2,
    created_by: "catalog-admin",
    credential_configured: true,
    enabled: true,
    environment: "production",
    health_check_interval_seconds: 3600,
    health_status: "healthy",
    id: "11111111-1111-4111-8111-111111111111",
    last_checked_at: "2026-07-30T06:00:00Z",
    lock_version: 3,
    name: "TuShare 配置",
    quota_policy: {},
    source_key: "tushare",
    updated_by: "catalog-admin",
  },
};

const sourceConnectors: SourceConnectorRead[] = [
  connectorFixture({ code: "akshare", credential_field_names: [], revision: 1 }),
  connectorFixture({ code: "tushare", credential_field_names: ["access_token"], revision: 2 }),
];

function connectorFixture(
  values: Pick<SourceConnectorRead, "code" | "credential_field_names" | "revision">,
): SourceConnectorRead {
  return {
    access_mode: "native_package",
    allowed_actions: ["view", "configure"],
    api_count: 3,
    capability_schema: {},
    config_schema: {},
    connector_version: "1.0.0",
    lifecycle_status: "active",
    package_documentation_url: "https://example.com",
    package_name: values.code,
    streams: [],
    version_label: "1.0.0",
    version_source: "library",
    ...values,
  };
}

const tushareApiCatalog: SourceConnectorApiCatalogRead = {
  access_mode: "native_package",
  connector_code: "tushare",
  connector_revision: 2,
  groups: [],
  package_documentation_url: "https://tushare.pro/document/2",
  package_name: "TuShare",
  package_version: "1.4.29",
};
