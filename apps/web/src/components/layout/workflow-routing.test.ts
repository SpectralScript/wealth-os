import { describe, expect, it } from "vitest";

import {
  getDataWorkflowPathState,
  getWorkflowWorkspace,
  normalizeWorkspace,
  workspaceFromPath,
} from "./workflow-routing";

describe("workflow-routing", () => {
  it("从中心页路径提取当前工作台", () => {
    expect(workspaceFromPath("/research/strategy-validation", "research")).toBe(
      "strategy-validation",
    );
    expect(workspaceFromPath("/research", "research")).toBeNull();
    expect(workspaceFromPath("/trading/plans/detail", "trading")).toBe("plans");
    expect(workspaceFromPath("/settings/system", "trading")).toBeNull();
  });

  it("把旧入口别名归并到当前中心工作台", () => {
    expect(normalizeWorkspace("orders", { orders: "plans" })).toBe("plans");
    expect(normalizeWorkspace("plans", { orders: "plans" })).toBe("plans");
    expect(normalizeWorkspace(null, { orders: "plans" })).toBeNull();
  });

  it("一次性解析中心页工作台并应用别名", () => {
    expect(
      getWorkflowWorkspace("/settings/brokers", "settings", {
        accounts: "trading-access",
        brokers: "trading-access",
      }),
    ).toBe("trading-access");
    expect(getWorkflowWorkspace("/reviews/performance", "reviews")).toBe("performance");
  });

  it("解析数据中心深链并把旧数据项入口归并到数据产品", () => {
    expect(getDataWorkflowPathState("/data/items/cn-a-daily-bars")).toEqual({
      initialProductCode: "cn-a-daily-bars",
      initialProviderCode: null,
      workspace: "products",
    });
    expect(getDataWorkflowPathState("/data/sources/tushare")).toEqual({
      initialProductCode: null,
      initialProviderCode: "tushare",
      workspace: "sources",
    });
    expect(getDataWorkflowPathState("/data/invalid")).toEqual({
      initialProductCode: null,
      initialProviderCode: null,
      workspace: null,
    });
  });
});
