import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routeMocks = vi.hoisted(() => ({
  pathname: "/dashboard",
  replace: vi.fn(),
  status: "anonymous" as "loading" | "authenticated" | "anonymous",
}));

vi.mock("next/navigation", () => ({
  usePathname: () => routeMocks.pathname,
  useRouter: () => ({
    replace: routeMocks.replace,
  }),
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
