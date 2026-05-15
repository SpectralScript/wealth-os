import { describe, expect, it } from "vitest";

import { cn } from "./utils";

describe("工具函数 cn", () => {
  it("合并 class 名并忽略假值", () => {
    expect(cn("flex", false && "hidden", null, undefined, "gap-2")).toBe("flex gap-2");
  });

  it("常见间距和颜色冲突时保留最后一个工具类", () => {
    expect(cn("p-2", "p-4", "bg-white", "bg-muted")).toBe("p-4 bg-muted");
  });

  it("不会把文本字号和文本颜色工具类归到同一组", () => {
    expect(cn("text-sm", "text-foreground")).toBe("text-sm text-foreground");
  });
});
