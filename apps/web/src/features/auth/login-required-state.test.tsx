import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const routeMocks = vi.hoisted(() => ({
  pathname: "/research/signal-desk",
  search: "symbol=600000.SS",
}));

vi.mock("next/navigation", () => ({
  usePathname: () => routeMocks.pathname,
  useSearchParams: () => new URLSearchParams(routeMocks.search),
}));

import { LoginRequiredState } from "./login-required-state";

describe("LoginRequiredState", () => {
  it("登录入口保留当前工作台路径和查询参数", () => {
    render(<LoginRequiredState>请先登录后查看研究。</LoginRequiredState>);

    expect(screen.getByText("请先登录后查看研究。")).toBeTruthy();
    expect(screen.getByRole("link", { name: "登录系统" }).getAttribute("href")).toBe(
      "/login?next=%2Fresearch%2Fsignal-desk%3Fsymbol%3D600000.SS",
    );
    const recoveryActions = screen.getByRole("group", { name: "登录恢复路径" });
    expect(within(recoveryActions).getByRole("link", { name: "登录系统" })).toBeTruthy();
    expect(within(recoveryActions).getByRole("link", { name: "返回今日总览" }).getAttribute("href")).toBe(
      "/dashboard",
    );
  });
});
