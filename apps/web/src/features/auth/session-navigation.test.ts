import { describe, expect, it } from "vitest";

import { getLoginRedirectPath, getPostLoginPath } from "./session-navigation";

describe("会话导航", () => {
  it("跳转登录页时保留请求的受保护路径", () => {
    expect(getLoginRedirectPath("/settings/sessions")).toBe("/login?next=%2Fsettings%2Fsessions");
  });

  it("跳转登录页时保留工作流标签参数", () => {
    expect(getLoginRedirectPath("/trading", "tab=orders")).toBe(
      "/login?next=%2Ftrading%3Ftab%3Dorders",
    );
  });

  it("只接受站内登录后跳转目标", () => {
    expect(getPostLoginPath("/dashboard")).toBe("/dashboard");
    expect(getPostLoginPath("https://example.com/phish")).toBe("/dashboard");
    expect(getPostLoginPath("//example.com/phish")).toBe("/dashboard");
  });
});
