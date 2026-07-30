import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import {
  createDataPlatformClient,
  DataPlatformApiError,
} from "@/lib/api/data-platform";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/assets",
}));

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("DM-32 数据平台前端基础设施", () => {
  it("只通过目标资产路径请求并使用稳定 query key", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], next_cursor: null, total: 0 }), {
        headers: { "Content-Type": "application/json" },
        status: 200,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const client = createDataPlatformClient("safe-token");
    await client.listAssets({ domain: "market", limit: 20 });

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/data/assets?");
    expect(url).not.toMatch(/products|items|provider-catalog/);
    expect(options.headers).toMatchObject({ Authorization: "Bearer safe-token" });
    expect(dataPlatformQueryKeys.assets.detail("cn_a_daily_bars")).toEqual([
      "data-platform",
      "assets",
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
            detail: { code: "permission_denied", message: "forbidden" },
          }),
          { headers: { "Content-Type": "application/json" }, status: 403 },
        ),
      ),
    );

    const error = await createDataPlatformClient("safe-token")
      .listAssets()
      .catch((reason: unknown) => reason);

    expect(error).toBeInstanceOf(DataPlatformApiError);
    expect(error).toMatchObject({
      code: "permission_denied",
      isPermissionDenied: true,
      message: "当前账号没有执行此操作的权限。",
      status: 403,
    });
  });

  it("提供与生产导航隔离的新工作区 frame", () => {
    render(
      <DataPlatformWorkspaceFrame description="查看目标资产契约。" title="数据资产">
        <p>目录内容</p>
      </DataPlatformWorkspaceFrame>,
    );

    expect(screen.getByTestId("data-platform-workspace")).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "数据平台工作区" })).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "数据资产" }).getAttribute("aria-current"),
    ).toBe("page");
    expect(screen.getByText("权威数据平台")).toBeTruthy();
    expect(screen.getByText("目录内容")).toBeTruthy();
  });
});
