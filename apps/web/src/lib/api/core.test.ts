import { describe, expect, it } from "vitest";

import { ApiClientError, getApiBaseUrl } from "@/lib/api/core";

describe("通用 API 错误契约", () => {
  it("浏览器统一通过同源代理访问 API", () => {
    expect(getApiBaseUrl()).toBe("/api-proxy");
  });

  it("优先读取后端统一错误详情和请求 ID", async () => {
    const response = new Response(
      JSON.stringify({
        detail: "兼容字段",
        error: {
          category: "upstream",
          code: "source_unavailable",
          diagnostics: { connector_code: "akshare" },
          message: "AKShare 原始接口请求失败。",
          request_id: "api-request-123",
          retryable: true,
          suggestion: "请检查网络和上游服务状态后重试。",
          title: "外部数据读取失败",
        },
      }),
      { status: 503 },
    );

    const error = await ApiClientError.fromResponse(response);

    expect(error).toMatchObject({
      category: "upstream",
      code: "source_unavailable",
      diagnostics: { connector_code: "akshare" },
      requestId: "api-request-123",
      retryable: true,
      serverMessage: "AKShare 原始接口请求失败。",
      status: 503,
      suggestion: "请检查网络和上游服务状态后重试。",
      title: "外部数据读取失败",
    });
  });

  it("兼容迁移前的字符串 detail", async () => {
    const response = new Response(JSON.stringify({ detail: "资源不存在。" }), {
      headers: { "X-Request-ID": "legacy-request-123" },
      status: 404,
    });

    const error = await ApiClientError.fromResponse(response);

    expect(error).toMatchObject({
      code: "resource_not_found",
      requestId: "legacy-request-123",
      serverMessage: "资源不存在。",
      status: 404,
    });
  });
});
