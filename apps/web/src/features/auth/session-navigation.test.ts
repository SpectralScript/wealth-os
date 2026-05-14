import { describe, expect, it } from "vitest";

import { getLoginRedirectPath, getPostLoginPath } from "./session-navigation";

describe("session navigation", () => {
  it("preserves the requested protected path when redirecting to login", () => {
    expect(getLoginRedirectPath("/settings/sessions")).toBe("/login?next=%2Fsettings%2Fsessions");
  });

  it("accepts only internal post-login destinations", () => {
    expect(getPostLoginPath("/dashboard")).toBe("/dashboard");
    expect(getPostLoginPath("https://example.com/phish")).toBe("/dashboard");
    expect(getPostLoginPath("//example.com/phish")).toBe("/dashboard");
  });
});
