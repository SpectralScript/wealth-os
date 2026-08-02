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

beforeEach(() => {
  notify.mockReset();
});

describe("DM-33B 外部数据源目录与详情", () => {
  it("以添加数据源代替页面内连接器区域", async () => {
    useClient({
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    expect(await screen.findByRole("heading", { name: "外部数据源" })).toBeTruthy();
    expect(screen.getByText(/外部返回值只在转换过程中短暂使用/)).toBeTruthy();
    expect(await screen.findByText("Tushare 生产源")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Tushare 生产源" })).toBeNull();
    expect(screen.getByRole("button", { name: "配置" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "详情" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "删除" })).toBeTruthy();
    expect(screen.getByText("TuShare 1.4.29")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "支持的连接器" })).toBeNull();
    expect(screen.getByRole("button", { name: "添加数据源" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^AKShare/ })).toBeNull();
  });

  it("从页面主按钮打开连接器选择模态框，再进入配置", async () => {
    useClient({
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    const addButton = await screen.findByRole("button", { name: "添加数据源" });
    await waitFor(() => expect((addButton as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(addButton);
    expect(screen.getByRole("heading", { name: "添加外部数据源" })).toBeTruthy();
    expect(screen.getByText(/选择本机已安装的来源包/)).toBeTruthy();
    expect(screen.getByText(/1094 个原始 API/)).toBeTruthy();
    expect(screen.getByText("无需账号凭证")).toBeTruthy();
    expect(screen.getByText(/355 个原始 API/)).toBeTruthy();
    expect(screen.getByText("需要 TuShare Token")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /AKShare 1\.18\.81/ }));
    expect(screen.getByRole("heading", { name: "配置 AKShare" })).toBeTruthy();
  });

  it("列表正式测试会展示详情并用于更新健康状态", async () => {
    const runSourceHealthCheck = vi.fn().mockResolvedValue({
      results: [
        {
          checked_at: "2026-07-31T02:00:00Z",
          error: {
            category: "network",
            code: "sdk_request_failed",
            diagnostics: { stream_key: "stock_zh_a_hist" },
            message: "AKShare 未能从上游服务读取测试数据。",
            request_id: null,
            retryable: true,
            suggestion: "请确认 API 服务可以访问外网，并检查上游服务状态后重试。",
            title: "AKShare 请求失败",
          },
          error_category: "network",
          error_code: "sdk_request_failed",
          id: "55555555-5555-4555-8555-555555555555",
          kind: "connectivity",
          latency_ms: 167,
          observed_schema_hash: null,
          quota_summary: {},
          source_id: sourceCatalog.source.id,
          source_stream_id: sourceStream.source_stream.id,
          status: "unhealthy",
        },
      ],
      source_id: sourceCatalog.source.id,
    });
    useClient({
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
      runSourceHealthCheck,
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "测试连接" }));
    expect(await screen.findByRole("heading", { name: "连接测试详情" })).toBeTruthy();
    expect(screen.getByText("连接测试未通过")).toBeTruthy();
    expect(screen.getByText("sdk_request_failed")).toBeTruthy();
    expect(runSourceHealthCheck).toHaveBeenCalledWith(sourceCatalog.source.id, {});
  });

  it("AKShare 支持单独测试，并在保存后以正式检测更新健康状态", async () => {
    const created = {
      allowed_actions: sourceCatalog.allowed_actions,
      source: {
        ...sourceCatalog.source,
        connector_code: "akshare",
        connector_revision: 1,
        credential_configured: true,
        health_status: "unknown",
        lock_version: 1,
        name: "AKShare 数据源",
        source_key: "akshare_primary",
      },
    };
    const refreshed = {
      ...created,
      source: { ...created.source, health_status: "healthy", lock_version: 2 },
    };
    const createSource = vi.fn().mockResolvedValue(created);
    const testSourceConnection = vi.fn().mockResolvedValue({
      connector_code: "akshare",
      connector_revision: 1,
      results: [
        {
          error: null,
          error_category: null,
          error_code: null,
          kind: "schema",
          latency_ms: 18,
          status: "healthy",
          stream_key: "stock_zh_a_hist",
        },
      ],
    });
    const runSourceHealthCheck = vi.fn().mockResolvedValue({
      results: [
        {
          checked_at: "2026-07-31T02:00:00Z",
          error: null,
          error_category: null,
          error_code: null,
          id: "55555555-5555-4555-8555-555555555555",
          kind: "schema",
          latency_ms: 28,
          observed_schema_hash: "wire-schema",
          quota_summary: {},
          source_id: created.source.id,
          source_stream_id: sourceStream.source_stream.id,
          status: "healthy",
        },
      ],
      source_id: created.source.id,
    });
    useClient({
      createSource,
      getSource: vi.fn().mockResolvedValue(refreshed),
      listSources: vi.fn().mockResolvedValue({ items: [], next_cursor: null, total: 0 }),
      runSourceHealthCheck,
      testSourceConnection,
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "添加数据源" }));
    fireEvent.click(screen.getByRole("button", { name: /AKShare 1\.18\.81/ }));
    expect(screen.getByText(/AKShare 无需账号凭证/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("数据源标识"), {
      target: { value: "akshare_primary" },
    });
    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));
    await waitFor(() => expect(testSourceConnection).toHaveBeenCalledOnce());
    expect(createSource).not.toHaveBeenCalled();
    expect(await screen.findByText("连接测试通过")).toBeTruthy();
    expect(screen.getByText("A 股历史行情")).toBeTruthy();
    expect(screen.getByText("原始数据结构")).toBeTruthy();
    expect(screen.getByText("18 毫秒")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "保存并测试" }));

    await waitFor(() => expect(createSource).toHaveBeenCalledOnce());
    expect(createSource.mock.calls[0][0]).toMatchObject({
      connector_code: "akshare",
      credential_ref: "vault://public/akshare",
      health_check_interval_seconds: 3600,
      source_key: "akshare_primary",
    });
    await waitFor(() => expect(runSourceHealthCheck).toHaveBeenCalledOnce());
    expect(await screen.findByText("28 毫秒")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "完成" }));
  });

  it("从 TuShare 切换到 AKShare 时清除旧的凭证校验错误", async () => {
    const testSourceConnection = vi.fn().mockResolvedValue({
      connector_code: "akshare",
      connector_revision: 1,
      results: [
        {
          error: null,
          error_category: null,
          error_code: null,
          kind: "schema",
          latency_ms: 16,
          status: "healthy",
          stream_key: "stock_zh_a_hist",
        },
      ],
    });
    useClient({
      listSources: vi.fn().mockResolvedValue({ items: [], next_cursor: null, total: 0 }),
      testSourceConnection,
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "添加数据源" }));
    fireEvent.click(screen.getByRole("button", { name: /TuShare 1\.4\.29/ }));
    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));
    expect(
      await screen.findByText("请填写 TuShare Token。"),
    ).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "取消" }));
    fireEvent.click(screen.getByRole("button", { name: "添加数据源" }));
    fireEvent.click(screen.getByRole("button", { name: /AKShare 1\.18\.81/ }));

    expect(screen.getByRole("heading", { name: "配置 AKShare" })).toBeTruthy();
    expect(screen.queryByText("请填写 TuShare Token。")).toBeNull();
    expect(screen.queryByText("连接测试未完成")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));
    await waitFor(() =>
      expect(testSourceConnection).toHaveBeenCalledWith({
        config: { timeout_seconds: 30 },
        connector_code: "akshare",
        connector_revision: 1,
        credential_ref: "vault://public/akshare",
      }),
    );
    expect(await screen.findByText("连接测试通过")).toBeTruthy();
  });

  it("连接测试未通过时展示失败原因、排查建议和技术代码", async () => {
    const testSourceConnection = vi.fn().mockResolvedValue({
      connector_code: "tushare",
      connector_revision: 2,
      results: [
        {
          error: {
            category: "authentication",
            code: "tushare_code_40101",
            diagnostics: { stream_key: "daily" },
            message: "TuShare 拒绝了当前 Token。",
            request_id: null,
            retryable: false,
            suggestion: "请重新填写 Token，并确认没有多余空格、Token 已启用且尚未失效。",
            title: "TuShare Token 无效",
          },
          error_category: "configuration",
          error_code: "tushare_code_40101",
          kind: "connectivity",
          latency_ms: 7,
          status: "unhealthy",
          stream_key: "daily",
        },
      ],
    });
    useClient({
      listSources: vi.fn().mockResolvedValue({ items: [], next_cursor: null, total: 0 }),
      testSourceConnection,
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "添加数据源" }));
    fireEvent.click(screen.getByRole("button", { name: /TuShare 1\.4\.29/ }));
    fireEvent.change(screen.getByLabelText("TuShare Token"), {
      target: { value: "invalid-token" },
    });
    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));

    expect(await screen.findByText("连接测试未通过")).toBeTruthy();
    expect(screen.getByText("TuShare Token 无效", { exact: true })).toBeTruthy();
    expect(screen.getByText(/没有多余空格/)).toBeTruthy();
    expect(screen.getByText("tushare_code_40101")).toBeTruthy();
    expect(screen.getByText("7 毫秒")).toBeTruthy();
  });

  it("TuShare 直接提交 Token，并由服务端负责加密保存", async () => {
    const createSource = vi.fn().mockResolvedValue({
      ...sourceCatalog,
      source: { ...sourceCatalog.source, lock_version: 1 },
    });
    useClient({
      createSource,
      listSources: vi.fn().mockResolvedValue({ items: [], next_cursor: null, total: 0 }),
      runSourceHealthCheck: vi.fn().mockRejectedValue(new Error("凭证不可用")),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "添加数据源" }));
    fireEvent.click(screen.getByRole("button", { name: /TuShare 1\.4\.29/ }));
    const tokenInput = screen.getByLabelText("TuShare Token");
    expect(tokenInput.getAttribute("type")).toBe("password");
    fireEvent.change(tokenInput, {
      target: { value: "fixture-tushare-token" },
    });
    fireEvent.click(screen.getByRole("button", { name: "保存并测试" }));

    await waitFor(() => expect(createSource).toHaveBeenCalledOnce());
    expect(createSource.mock.calls[0][0]).toMatchObject({
      config: {
        timeout_seconds: 30,
      },
      connector_code: "tushare",
      credentials: { access_token: "fixture-tushare-token" },
      health_check_interval_seconds: 3600,
    });
  });

  it("通过模态框查看和修改已配置数据源，不进入详情页面", async () => {
    const updateSource = vi.fn().mockResolvedValue({
      ...sourceCatalog,
      source: { ...sourceCatalog.source, name: "TuShare 主连接", lock_version: 4 },
    });
    const testSourceConnection = vi.fn().mockResolvedValue({
      connector_code: "tushare",
      connector_revision: 2,
      results: [
        {
          error: null,
          error_category: null,
          error_code: null,
          kind: "schema",
          latency_ms: 25,
          status: "healthy",
          stream_key: "daily",
        },
      ],
    });
    useClient({
      listSourceStreams: vi.fn().mockResolvedValue([sourceStream]),
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
      testSourceConnection,
      updateSource,
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "配置" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("数据源名称"), {
      target: { value: "TuShare 主连接" },
    });
    fireEvent.click(screen.getByRole("button", { name: "测试连接" }));
    await waitFor(() =>
      expect(testSourceConnection).toHaveBeenCalledWith(
        expect.objectContaining({
          source_id: sourceCatalog.source.id,
        }),
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: "保存配置" }));
    await waitFor(() => expect(updateSource).toHaveBeenCalledOnce());
    expect(updateSource.mock.calls[0][1]).toMatchObject({
      expected_lock_version: 3,
      name: "TuShare 主连接",
    });

    fireEvent.click(screen.getByRole("button", { name: "详情" }));
    expect(await screen.findByRole("heading", { name: "外部数据源详情" })).toBeTruthy();
    expect(await screen.findByText(/共提供 355\s*个原始 API/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "查看原始 API 目录" }));
    expect(
      await screen.findByRole("heading", { name: "TuShare 原始 API 目录" }),
    ).toBeTruthy();
    expect((await screen.findAllByText("daily")).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("A 股日线行情").length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByRole("link", { name: "查看原始 API 文档" }).getAttribute("href"),
    ).toBe("https://tushare.pro/document/2?doc_id=27");
    expect(screen.queryByRole("link", { name: /详情/ })).toBeNull();
  });

  it("在二级模态框中按多级目录和搜索查看 AKShare 原始 API", async () => {
    const akshareSource: DataSourceCatalogRead = {
      ...sourceCatalog,
      source: {
        ...sourceCatalog.source,
        connector_code: "akshare",
        connector_revision: 1,
        credential_configured: false,
        name: "AKShare 公共数据源",
      },
    };
    useClient({
      getSourceConnectorApis: vi.fn().mockResolvedValue(akshareApiCatalog),
      listSourceStreams: vi.fn().mockResolvedValue([]),
      listSources: vi.fn().mockResolvedValue({
        items: [akshareSource],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "详情" }));
    fireEvent.click(await screen.findByRole("button", { name: "查看原始 API 目录" }));
    expect(
      await screen.findByRole("heading", { name: "AKShare 原始 API 目录" }),
    ).toBeTruthy();
    expect(screen.getByText("共 1094 个接口")).toBeTruthy();
    expect(
      await screen.findByRole("button", { name: /AKShare 股票数据/ }),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: /AKShare 指数数据/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /AKShare 宏观数据/ })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("搜索原始 API"), {
      target: { value: "macro_cnbs" },
    });
    expect((await screen.findAllByText("中国宏观杠杆率")).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("macro_cnbs").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/国家金融与发展实验室/)).toBeTruthy();
    expect(screen.getByText("原始 API")).toBeTruthy();
  });

  it("通过确认模态框删除数据源并说明缓存影响", async () => {
    const deleteSource = vi.fn().mockResolvedValue(undefined);
    useClient({
      deleteSource,
      listSources: vi.fn().mockResolvedValue({
        items: [sourceCatalog],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "删除" }));
    expect(screen.getByText(/现有标准数据缓存不会随连接一并删除/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "确认删除" }));
    await waitFor(() =>
      expect(deleteSource).toHaveBeenCalledWith(
        sourceCatalog.source.id,
        sourceCatalog.source.lock_version,
      ),
    );
  });

  it("只读账号可查看详情，并清楚说明受限操作", async () => {
    useClient({
      listSourceConnectors: vi.fn().mockResolvedValue(
        sourceConnectors.map((connector) => ({
          ...connector,
          allowed_actions: ["view"],
        })),
      ),
      listSources: vi.fn().mockResolvedValue({
        items: [{ ...sourceCatalog, allowed_actions: ["view", "view_streams"] }],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataSourcesWorkspace />);

    expect(await screen.findByText("当前账号为只读访问")).toBeTruthy();
    expect(screen.getByText(/测试连接、修改配置、添加或删除数据源需要数据源管理权限/)).toBeTruthy();
    expect((await screen.findByRole("button", { name: "配置" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect((screen.getByRole("button", { name: "详情" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
    expect((screen.getByRole("button", { name: "删除" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("展示原始数据流、额度与生成的标准数据，但绝不回显凭证引用", async () => {
    useDetailClient(sourceCatalog, [sourceStream]);

    renderWithQuery(<DataSourceDetailWorkspace sourceId={sourceCatalog.source.id} />);

    expect(await screen.findByText("cn_a_daily_bars")).toBeTruthy();
    expect(screen.getByText(/不会展示完整 Token/)).toBeTruthy();
    const credential = screen.getByLabelText("新的 TuShare Token");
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
    expect((screen.getByLabelText("新的 TuShare Token") as HTMLInputElement).disabled).toBe(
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
          error: null,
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
    client: {
      getSourceConnectorApis: vi.fn().mockResolvedValue(tushareApiCatalog),
      listSourceConnectors: vi.fn().mockResolvedValue(sourceConnectors),
      ...methods,
    } as DataPlatformClient,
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
  allowed_actions: [
    "view",
    "view_streams",
    "update",
    "health_check",
    "update_credentials",
    "delete",
  ],
  source: {
    compliance_policy: {},
    config: { endpoint: "https://api.tushare.pro" },
    connector_code: "tushare",
    connector_revision: 2,
    created_by: "catalog-admin",
    credential_configured: true,
    environment: "production",
    health_check_interval_seconds: 3600,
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
    stream_key: "daily",
    stream_revision: 1,
    timeout_override: { seconds: 30 },
  },
};

const tushareApiCatalog: SourceConnectorApiCatalogRead = {
  access_mode: "native_package",
  connector_code: "tushare",
  connector_revision: 2,
  package_documentation_url: "https://tushare.pro/document/2",
  package_name: "TuShare",
  package_version: "1.4.29",
  groups: [
    {
      apis: [
        {
          api_name: "daily",
          category_path: ["行情数据", "股票行情"],
          description: "读取 TuShare Pro 的 A 股未复权日线行情。",
          display_name: "A 股日线行情",
          documentation_url: "https://tushare.pro/document/2?doc_id=27",
          parameters: [],
        },
      ],
      code: "stock",
      documentation_url: "https://tushare.pro/document/2",
      title: "TuShare 股票数据",
    },
  ],
};

const akshareApiCatalog: SourceConnectorApiCatalogRead = {
  access_mode: "native_package",
  connector_code: "akshare",
  connector_revision: 1,
  package_documentation_url: "https://akshare.akfamily.xyz/data/index.html",
  package_name: "AKShare",
  package_version: "1.18.81",
  groups: [
    {
      apis: [
        {
          api_name: "stock_zh_a_hist",
          category_path: ["A股", "历史行情数据"],
          description: "东方财富-沪深京 A 股日频率数据。",
          display_name: "历史行情数据-东财",
          documentation_url: "https://akshare.akfamily.xyz/data/stock/stock.html#id24",
          parameters: [
            { description: "股票代码", name: "symbol", type: "str" },
          ],
        },
      ],
      code: "stock",
      documentation_url: "https://akshare.akfamily.xyz/data/stock/stock.html",
      title: "AKShare 股票数据",
    },
    {
      apis: [
        {
          api_name: "stock_zh_index_spot_em",
          category_path: ["A股股票指数"],
          description: "东方财富网-行情中心-沪深京指数。",
          display_name: "实时行情数据-东财",
          documentation_url: "https://akshare.akfamily.xyz/data/index/index.html",
          parameters: [],
        },
      ],
      code: "index",
      documentation_url: "https://akshare.akfamily.xyz/data/index/index.html",
      title: "AKShare 指数数据",
    },
    {
      apis: [
        {
          api_name: "macro_cnbs",
          category_path: ["中国宏观"],
          description: "中国国家金融与发展实验室-中国宏观杠杆率数据。",
          display_name: "中国宏观杠杆率",
          documentation_url: "https://akshare.akfamily.xyz/data/macro/macro.html",
          parameters: [],
        },
      ],
      code: "macro",
      documentation_url: "https://akshare.akfamily.xyz/data/macro/macro.html",
      title: "AKShare 宏观数据",
    },
  ],
};

const sourceConnectors: SourceConnectorRead[] = [
  {
    access_mode: "native_package",
    allowed_actions: ["view", "create_source"],
    api_count: 1094,
    capability_schema: {},
    code: "akshare",
    config_schema: {},
    connector_version: "1.18.81",
    credential_field_names: [],
    lifecycle_status: "active",
    package_documentation_url: "https://akshare.akfamily.xyz/data/index.html",
    package_name: "AKShare",
    revision: 1,
    streams: [
      {
        capability_code: "equity_daily_bar",
        description: "读取沪深京 A 股日频历史行情。",
        display_name: "A 股历史行情",
        documentation_url: "https://akshare.akfamily.xyz/data/stock/stock.html#id24",
        id: "44444444-4444-4444-8444-444444444444",
        lifecycle_status: "active",
        page_limit: null,
        pagination_mode: "none",
        response_schema_hash: `sha256:${"a".repeat(64)}`,
        revision: 1,
        stream_key: "stock_zh_a_hist",
        supports_backfill: true,
        supports_incremental: true,
      },
    ],
    version_label: "AKShare 1.18.81",
    version_source: "library",
  },
  {
    access_mode: "native_package",
    allowed_actions: ["view", "create_source"],
    api_count: 355,
    capability_schema: {},
    code: "tushare",
    config_schema: {},
    connector_version: "1.4.29",
    credential_field_names: ["access_token"],
    lifecycle_status: "active",
    package_documentation_url: "https://tushare.pro/document/2",
    package_name: "TuShare",
    revision: 2,
    streams: [
      {
        capability_code: "equity_daily_bar",
        description: "读取 TuShare Pro 的 A 股未复权日线行情。",
        display_name: "A 股日线行情",
        documentation_url: "https://tushare.pro/document/2?doc_id=27",
        id: "55555555-5555-4555-8555-555555555555",
        lifecycle_status: "active",
        page_limit: 6000,
        pagination_mode: "offset",
        response_schema_hash: `sha256:${"b".repeat(64)}`,
        revision: 1,
        stream_key: "daily",
        supports_backfill: true,
        supports_incremental: true,
      },
    ],
    version_label: "TuShare 1.4.29",
    version_source: "library",
  },
];
