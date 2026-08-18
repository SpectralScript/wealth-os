import { describe, expect, it } from "vitest";

import { getLoginRedirectPath, getPostLoginPath } from "./session-navigation";

describe("会话导航", () => {
  it("跳转登录页时保留请求的受保护路径", () => {
    expect(getLoginRedirectPath("/settings/sessions")).toBe("/login?next=%2Fsettings%2Fsessions");
  });

  it("跳转登录页时保留业务查询参数", () => {
    expect(getLoginRedirectPath("/decisions/proposals", "source_type=signal")).toBe(
      "/login?next=%2Fdecisions%2Fproposals%3Fsource_type%3Dsignal",
    );
  });

  it("只接受站内登录后跳转目标", () => {
    expect(getPostLoginPath("/home")).toBe("/home");
    expect(getPostLoginPath("https://example.com/phish")).toBe("/home");
    expect(getPostLoginPath("//example.com/phish")).toBe("/home");
  });
});
