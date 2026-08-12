import { describe, expect, it } from "vitest";

import {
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
    expect(workspaceFromPath("/trading/rebalance/detail", "trading")).toBe("rebalance");
    expect(workspaceFromPath("/settings/system", "trading")).toBeNull();
  });

  it("只在仍明确声明的业务别名中做归一化", () => {
    expect(normalizeWorkspace("orders", { orders: "plans" })).toBe("plans");
    expect(normalizeWorkspace("plans", { orders: "plans" })).toBe("plans");
    expect(normalizeWorkspace(null, { orders: "plans" })).toBeNull();
  });

  it("一次性解析中心页且不兼容已经失效的设置路径", () => {
    expect(getWorkflowWorkspace("/settings/brokers", "settings")).toBe("brokers");
    expect(getWorkflowWorkspace("/reviews/performance", "reviews")).toBe("performance");
  });

});
