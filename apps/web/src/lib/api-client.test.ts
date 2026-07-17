import { afterEach, describe, expect, it, vi } from "vitest";

import { register } from "./api-client";

describe("api-client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("注册接口返回结构化校验错误时展示可读字段和原因", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [
              {
                loc: ["body", "password"],
                msg: "String should have at least 8 characters",
                type: "string_too_short",
              },
            ],
          }),
          {
            headers: { "Content-Type": "application/json" },
            status: 422,
          },
        ),
      ),
    );

    await expect(
      register({
        display_name: "Chrome 核验用户",
        email: "chrome@example.com",
        password: "short",
      }),
    ).rejects.toThrow("password：String should have at least 8 characters");
  });
});
