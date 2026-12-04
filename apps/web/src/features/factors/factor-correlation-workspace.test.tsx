import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorCorrelationWorkspace } from "./factor-correlation-workspace";

const mocks = vi.hoisted(() => ({ publication: vi.fn(), publications: vi.fn() }));
vi.mock("@/lib/api/factor-catalog", () => ({
  fetchFactorPublication: mocks.publication,
  fetchFactorPublications: mocks.publications,
}));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "research-token", user: { id: "researcher" } }),
}));

describe("因子相关性工作区", () => {
  it("读取已发布矩阵并在浏览器核对热力格子的样本量", async () => {
    const one = { correlation: 1, common_count: 32, used_count: 32, section_count: 8, status: "available" } as const;
    const negative = { correlation: -0.91, common_count: 30, used_count: 28, section_count: 7, status: "available" } as const;
    const missing = { correlation: null, common_count: 2, used_count: 0, section_count: 0, status: "insufficient" } as const;
    const header = { id: "report", kind: "comparison", created_at: "2026-09-01T00:00:00Z",
      scope: { object_type: "stock", start: "2026-08-01", end: "2026-09-01", groups: [], symbols: ["000001.SZ"] } };
    mocks.publications.mockResolvedValue([header]);
    mocks.publication.mockResolvedValue({ ...header, comparison: {
      state: "available", method: "spearman", threshold: 0.8, mode: "cross_section",
      scope: { object_type: "stock", start: "2026-08-01", end: "2026-09-01", groups: [], symbols: ["000001.SZ"] },
      columns: ["动量", "斜率", "盈利收益率"].map((name, i) => ({
        factor_id: `security.test.factor_${i}`, definition_id: `test_${i}`, name,
        eligible_count: 32, status: "available",
      })),
      matrix: [[one, negative, missing], [negative, one, missing], [missing, missing, one]],
      clusters: [{ members: [0, 1], minimum_absolute_correlation: 0.91 }],
    } satisfies OpenApiSchemas["FactorCorrelationRead"] });
    render(<QueryClientProvider client={new QueryClient()}>
      <FactorCorrelationWorkspace />
    </QueryClientProvider>);
    const table = await screen.findByRole("table", { name: "因子相关性矩阵" });
    expect(screen.getByText(/复核组 1 · 最低绝对相关 0.91/)).toBeTruthy();
    expect(screen.getByText("共同观测 30 · 计入统计 28 · 有效截面 7")).toBeTruthy();
    const cell = within(table).getByRole("button", { name: "1 · 动量与3 · 盈利收益率，共同样本不足" });
    fireEvent.click(cell);
    expect(cell.getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("共同观测 2 · 计入统计 0 · 有效截面 0")).toBeTruthy();
    expect(mocks.publications).toHaveBeenCalledWith("research-token", "comparison", undefined, expect.any(AbortSignal));
    expect(mocks.publication).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "运行增量检验" })).toBeNull();
  });
});
