import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import {
  DataPlatformErrorState,
  formatStandardDataPreviewValue,
} from "@/features/data-platform/data-platform-presenters";
import {
  createDataPlatformClient,
  DataPlatformApiError,
} from "@/lib/api/data-platform";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("DM-32 数据平台前端基础设施", () => {
  it("只通过标准数据产品目录请求并使用稳定 query key", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], next_cursor: null, total: 0 }), {
        headers: { "Content-Type": "application/json" },
        status: 200,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const client = createDataPlatformClient("safe-token");
    await client.listStandardData("日线");

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/data/standard-items?search=");
    expect(url).not.toMatch(/\/(?:products|items|provider-catalog)(?:[/?]|$)/);
    expect(options.headers).toMatchObject({ Authorization: "Bearer safe-token" });
    expect(dataPlatformQueryKeys.standardData.detail("cn_a_daily_bars")).toEqual([
      "data-platform",
      "standard-data",
      "detail",
      "cn_a_daily_bars",
    ]);
  });

  it("将结构化错误映射为可恢复的中文错误", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: {
              code: "permission_denied",
              diagnostics: { stage: "authorize" },
              message: "forbidden",
            },
          }),
          { headers: { "Content-Type": "application/json" }, status: 403 },
        ),
      ),
    );

    const error = await createDataPlatformClient("safe-token")
      .listStandardData()
      .catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(DataPlatformApiError);
    expect(error).toMatchObject({
      code: "permission_denied",
      isPermissionDenied: true,
      message: "当前账号没有执行此操作的权限。",
      serverMessage: "forbidden",
      status: 403,
    });
    expect((error as DataPlatformApiError).diagnostics).toEqual({ stage: "authorize" });
  });

  it("将浏览器网络失败转换为可排查的数据平台错误", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const error = await createDataPlatformClient("safe-token")
      .listStandardData()
      .catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(DataPlatformApiError);
    expect(error).toMatchObject({
      category: "network",
      code: "network_unavailable",
      message: "浏览器无法连接数据平台 API，请检查本地服务和访问地址。",
      retryable: true,
      status: 0,
      title: "数据平台 API 无法连接",
    });
    expect((error as DataPlatformApiError).serverMessage).toContain("API_INTERNAL_BASE_URL");
  });

  it("按需展示标准数据错误的外部服务原始详情", () => {
    const error = new DataPlatformApiError({
      category: "upstream",
      code: "source_unavailable",
      diagnostics: {
        api_name: "daily",
        connector_code: "tushare",
        original_error_message: "抱歉，您没有访问该接口的权限",
        original_error_type: "Exception",
        stage: "request_source_api",
      },
      message: "tushare.daily 请求失败：当前凭证没有接口权限。",
      requestId: "data-request-123",
      retryable: false,
      status: 503,
      suggestion: "请检查 TuShare Token 的接口权限。",
      title: "外部数据读取失败",
    });

    render(<DataPlatformErrorState error={error} />);

    expect(screen.getByText("外部数据读取失败")).toBeTruthy();
    expect(screen.getByText(/tushare\.daily 请求失败/)).toBeTruthy();
    expect(screen.getByText(/请检查 TuShare Token 的接口权限/)).toBeTruthy();
    expect(screen.getByText("data-request-123")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "查看技术详情" }));
    expect(screen.getByText(/抱歉，您没有访问该接口的权限/)).toBeTruthy();
    expect(screen.getByText(/request_source_api/)).toBeTruthy();
  });

  it("数据工作区只呈现页面标题与当前内容", () => {
    render(
      <DataPlatformWorkspaceFrame description="测试说明" title="标准数据">
        <div>工作区内容</div>
      </DataPlatformWorkspaceFrame>,
    );

    expect(screen.getByText("标准数据")).toBeTruthy();
    expect(screen.getByText("工作区内容")).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "数据工作流" })).toBeNull();
  });

  it("以稳定精度展示标准数据预览值", () => {
    expect(formatStandardDataPreviewValue(1925298924.8200002)).toBe("1925298924.82");
    expect(formatStandardDataPreviewValue(119371535.00000001)).toBe("119371535");
    expect(formatStandardDataPreviewValue(null)).toBe("—");
    expect(formatStandardDataPreviewValue(true)).toBe("是");
  });

  it("工作区只呈现当前页面内容，不重复左侧边栏导航", () => {
    render(
      <DataPlatformWorkspaceFrame description="查看标准数据约定。" title="标准数据">
        <p>目录内容</p>
      </DataPlatformWorkspaceFrame>,
    );

    expect(screen.getByTestId("data-platform-workspace")).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "数据平台工作区" })).toBeNull();
    expect(
      screen.queryByText(
        "所有工作区共享同一数据资产契约、Snapshot、Release、Lineage 与查询证据。",
      ),
    ).toBeNull();
    expect(screen.getByText("数据管理中心")).toBeTruthy();
    expect(screen.getByText("目录内容")).toBeTruthy();
  });
});
