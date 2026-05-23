import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routeMocks = vi.hoisted(() => ({
  pathname: "/dashboard",
  replace: vi.fn(),
  search: "",
  status: "anonymous" as "loading" | "authenticated" | "anonymous",
}));

vi.mock("next/navigation", () => ({
  usePathname: () => routeMocks.pathname,
  useRouter: () => ({
    replace: routeMocks.replace,
  }),
  useSearchParams: () => new URLSearchParams(routeMocks.search),
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    status: routeMocks.status,
  }),
}));

import { ProtectedRoute } from "./protected-route";

describe("受保护路由", () => {
  beforeEach(() => {
    routeMocks.pathname = "/dashboard";
    routeMocks.replace.mockClear();
    routeMocks.search = "";
    routeMocks.status = "anonymous";
  });

  it("匿名访问者会带着受保护目标跳转到登录页", async () => {
    render(
      <ProtectedRoute>
        <p>Private workspace</p>
      </ProtectedRoute>,
    );

    await waitFor(() => {
      expect(routeMocks.replace).toHaveBeenCalledWith("/login?next=%2Fdashboard");
    });
    expect(screen.queryByText("Private workspace")).toBeNull();
  });

  it("匿名访问者跳转登录页时会保留业务查询参数", async () => {
    routeMocks.pathname = "/trading/plans";
    routeMocks.search = "source_type=signal";

    render(
      <ProtectedRoute>
        <p>Private workspace</p>
      </ProtectedRoute>,
    );

    await waitFor(() => {
      expect(routeMocks.replace).toHaveBeenCalledWith(
        "/login?next=%2Ftrading%2Fplans%3Fsource_type%3Dsignal",
      );
    });
  });

  it("恢复会话时隐藏受保护内容", () => {
    routeMocks.status = "loading";

    render(
      <ProtectedRoute>
        <p>Private workspace</p>
      </ProtectedRoute>,
    );

    expect(screen.getByText("正在恢复安全会话...")).toBeTruthy();
    expect(screen.queryByText("Private workspace")).toBeNull();
  });

  it("已认证用户可以看到受保护内容", () => {
    routeMocks.status = "authenticated";

    render(
      <ProtectedRoute>
        <p>Private workspace</p>
      </ProtectedRoute>,
    );

    expect(screen.getByText("Private workspace")).toBeTruthy();
  });
});
