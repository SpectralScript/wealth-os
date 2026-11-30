import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { ApiClientError } from "@/lib/api/core";

describe("通用错误详情", () => {
  it("显示可复用的原因、建议、追踪信息和安全诊断", () => {
    const error = new ApiClientError(
      {
        category: "network",
        code: "http_transport_failed",
        diagnostics: { original_error_type: "TimeoutError" },
        message: "API 服务无法连接外部数据服务。",
        request_id: "request-123",
        retryable: true,
        suggestion: "请检查外网、代理和 DNS 后重试。",
        title: "外部数据服务无法访问",
      },
      503,
    );
    const retry = vi.fn();

    render(<ApiErrorAlert error={error} onRetry={retry} />);

    expect(screen.getByText("外部数据服务无法访问")).toBeTruthy();
    expect(screen.getByText("API 服务无法连接外部数据服务。")).toBeTruthy();
    expect(screen.getByText(/检查外网、代理和 DNS/)).toBeTruthy();
    expect(screen.getByText("request-123")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "查看技术详情" }));
    expect(screen.getByText(/TimeoutError/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("把通用英文错误译成中文，并保留接口原文和请求编号", async () => {
    const error = await ApiClientError.fromResponse(
      new Response(JSON.stringify({ detail: "Not Found" }), {
        headers: { "X-Request-ID": "legacy-404" },
        status: 404,
      }),
    );

    render(<ApiErrorAlert error={error} />);
    expect(screen.getByText("找不到所需内容。")).toBeTruthy();
    expect(screen.getByText("legacy-404")).toBeTruthy();
    expect(error.serverMessage).toBe("Not Found");
  });
});
