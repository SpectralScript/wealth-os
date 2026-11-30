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

describe("数据源配置工作区", () => {
  it("按固定连接器展示待配置、已禁用和已启用状态", async () => {
    useClient();
    renderWithQuery(<DataSourcesWorkspace />);

    expect(screen.getByRole("heading", { name: "数据源" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "数据工作流" })).toBeNull();
    const navigation = await screen.findByRole("navigation", { name: "数据源列表" });
    expect(within(navigation).getByRole("button", { name: /AKShare/, pressed: true })).toBeTruthy();
    expect(within(navigation).getByText("待配置")).toBeTruthy();
    expect(within(navigation).getByText("已启用")).toBeTruthy();
    expect(screen.queryByText(/添加数据源|删除数据源/)).toBeNull();
  });

  it("保存 AKShare 的无凭证配置，默认保持禁用", async () => {
    const configured = akshareSourceCatalog(false);
    const configureSource = vi.fn().mockResolvedValue(configured);
    useClient({ configureSource });
    renderWithQuery(<DataSourcesWorkspace />);

    const trigger = await screen.findByRole("button", { name: "配置" });
    fireEvent.click(trigger);
    expect(screen.getByRole("heading", { name: "配置 AKShare" })).toBeTruthy();
    expect(screen.getByText(/此来源无需账号凭证/)).toBeTruthy();
    expect(screen.queryByLabelText("TuShare Token")).toBeNull();
    fireEvent.change(screen.getByLabelText("连接超时时间（秒）"), { target: { value: "45" } });
    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

    await waitFor(() => expect(configureSource).toHaveBeenCalledOnce());
    expect(configureSource).toHaveBeenCalledWith(
      "akshare",
      expect.objectContaining({
        config: { timeout_seconds: 45 },
        enabled: false,
        expected_lock_version: null,
      }),
    );
    expect(configureSource.mock.calls[0][1]).not.toHaveProperty("credential_ref");
    expect(configureSource.mock.calls[0][1]).not.toHaveProperty("credentials");
    await waitFor(() => expect(document.activeElement).toBe(trigger));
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
        items: [{ ...sourceCatalog, allowed_actions: ["view", "configure", "enable"], source: { ...sourceCatalog.source, enabled: false } }],
        next_cursor: null,
        total: 1,
      }),
    });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();

    expect(screen.queryByRole("button", { name: "测试连接" })).toBeNull();
    expect(await screen.findByRole("button", { name: "启用" })).toBeTruthy();
  });

  it("启停后同时刷新授权状态与能力提示", async () => {
    let enabled = true;
    const listSourceConnectors = vi.fn().mockImplementation(async () => sourceConnectors.map((item) => ({
      ...item,
      availability: {
        code: enabled ? "not_integrated" : "disabled",
        message: enabled ? "来源执行尚未接通。" : "来源配置已禁用。",
        dependency_installed: true, configuration_state: "configured",
        execution_admitted: false, health_status: "unknown",
      },
    })));
    useClient({
      listSources: vi.fn().mockImplementation(async () => ({
        items: [{
          ...sourceCatalog,
          allowed_actions: ["view", "configure", enabled ? "disable" : "enable"],
          source: { ...sourceCatalog.source, enabled },
        }],
        next_cursor: null, total: 1,
      })),
      listSourceConnectors,
      setSourceEnabled: vi.fn().mockImplementation(async () => {
        enabled = false;
        return { ...sourceCatalog, source: { ...sourceCatalog.source, enabled } };
      }),
    });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();
    expect(screen.getByText("来源执行尚未接通。")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", {
      name: "禁用",
      description: "禁用后会停止新的读取授权与连接检查，已保存的数据仍可查看。",
    }));
    expect(await screen.findByRole("button", { name: "启用" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /TuShare 已禁用/, pressed: true })).toBeTruthy();
    await waitFor(() => expect(listSourceConnectors).toHaveBeenCalledTimes(2));
    expect(screen.getByText("来源配置已禁用。")).toBeTruthy();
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

  it("只读账号不显示配置、测试或启停动作", async () => {
    useClient({
      listSourceConnectors: vi.fn().mockResolvedValue(
        sourceConnectors.map((item) => ({ ...item, allowed_actions: ["view"] })),
      ),
      listSources: vi.fn().mockResolvedValue({
        items: [{ ...sourceCatalog, allowed_actions: ["view"] }], total: 1, next_cursor: null,
      }),
    });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();
    expect(screen.getByText("当前账号只能查看")).toBeTruthy();
    for (const name of ["配置", "测试连接", "启用", "禁用"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
  });

  it("缺少依赖仍显示真实目录，未接通时不提供在线测试", async () => {
    useClient({
      listSourceConnectors: vi.fn().mockResolvedValue([{
        ...sourceConnectors[0], capability_schema: { probe_supported: false },
        availability: {
          code: "dependency_missing", message: "缺少来源可选依赖。",
          dependency_installed: false, configuration_state: "not_configured",
          execution_admitted: false, health_status: "unknown",
        },
      }]),
    });
    renderWithQuery(<DataSourcesWorkspace />);
    await screen.findByText("缺少来源依赖");
    expect(screen.getByRole("button", { name: "查看能力与字段" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "配置" }));
    expect(screen.queryByRole("button", { name: "测试配置" })).toBeNull();
    expect(screen.getByRole("button", { name: "保存配置" })).toBeTruthy();
  });

  it("能力目录展示公开字段与单位，不把未知单位或 schema 当作数据就绪", async () => {
    useClient({
      getSourceConnectorApis: vi.fn().mockResolvedValue({
        ...tushareApiCatalog,
        groups: [{
          code: "standard", title: "标准数据定义", documentation_url: null,
          apis: [{
            api_name: "fund_prices", display_name: "fund_prices", description: "公共标准数据定义",
            category_path: ["标准数据"], documentation_url: null, parameters: [],
            referenced_by: [], source_replica_asset_keys: [], schema_hash: "sha256:public-schema",
            history_mode: "current_restated", data_fields: [
              { name: "close", type: "double", nullable: false, unit: "CNY/unit" },
              { name: "volume", type: "double", nullable: true, unit: null },
            ],
          }],
        }],
      }),
    });
    renderWithQuery(<DataSourcesWorkspace />);
    await selectTushare();
    const trigger = screen.getByRole("button", { name: "查看能力与字段" });
    fireEvent.click(trigger);
    const dialog = await screen.findByRole("dialog", { name: "TuShare 来源能力目录" });
    expect(await within(dialog).findByText("CNY/unit")).toBeTruthy();
    expect(within(dialog).getByText("未声明")).toBeTruthy();
    expect(within(dialog).getByText("sha256:public-schema")).toBeTruthy();
    expect(within(dialog).queryByText("标准数据已引用")).toBeNull();
    expect(within(dialog).getByText(/公共目录未声明输入参数/)).toBeTruthy();
    fireEvent.click(within(dialog).getAllByRole("button", { name: "关闭" })[0]);
    await waitFor(() => expect(document.activeElement).toBe(trigger));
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
    capability_schema: { probe_supported: true },
    config_schema: { properties: { timeout_seconds: { type: "number" } } },
    connector_version: "1.0.0",
    lifecycle_status: "active",
    package_documentation_url: "https://example.com",
    package_name: values.code === "akshare" ? "AKShare" : "TuShare",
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
