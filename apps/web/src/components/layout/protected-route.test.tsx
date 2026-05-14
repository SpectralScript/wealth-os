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

describe("ProtectedRoute", () => {
  beforeEach(() => {
    routeMocks.pathname = "/dashboard";
    routeMocks.replace.mockClear();
    routeMocks.status = "anonymous";
  });

  it("redirects anonymous visitors to login with the protected destination", async () => {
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

  it("keeps protected content hidden while restoring a session", () => {
    routeMocks.status = "loading";

    render(
      <ProtectedRoute>
        <p>Private workspace</p>
      </ProtectedRoute>,
    );

    expect(screen.getByText("Restoring secure session...")).toBeTruthy();
    expect(screen.queryByText("Private workspace")).toBeNull();
  });

  it("renders protected content for authenticated users", () => {
    routeMocks.status = "authenticated";

    render(
      <ProtectedRoute>
        <p>Private workspace</p>
      </ProtectedRoute>,
    );

    expect(screen.getByText("Private workspace")).toBeTruthy();
  });
});
