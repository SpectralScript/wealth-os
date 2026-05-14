import { describe, expect, it } from "vitest";

import { cn } from "./utils";

describe("cn", () => {
  it("joins class names while ignoring falsey values", () => {
    expect(cn("flex", false && "hidden", null, undefined, "gap-2")).toBe("flex gap-2");
  });

  it("keeps the last conflicting utility for common spacing and color groups", () => {
    expect(cn("p-2", "p-4", "bg-white", "bg-muted")).toBe("p-4 bg-muted");
  });

  it("does not collapse text size and text color utilities into the same group", () => {
    expect(cn("text-sm", "text-foreground")).toBe("text-sm text-foreground");
  });
});
