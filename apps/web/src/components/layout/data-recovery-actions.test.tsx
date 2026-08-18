import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DataRecoveryActionGroup } from "./data-recovery-actions";

describe("DataRecoveryActionGroup", () => {
  it("提供统一的数据恢复路径按钮", () => {
    render(
      <DataRecoveryActionGroup
        groupLabel="行情数据恢复路径"
        primaryLabel="同步行情数据"
        secondaryLabel="查看数据项"
      />,
    );

    const group = screen.getByRole("group", { name: "行情数据恢复路径" });
    expect(within(group).getByRole("link", { name: "同步行情数据" }).getAttribute("href")).toBe(
      "/data/sources",
    );
    expect(within(group).getByRole("link", { name: "查看数据项" }).getAttribute("href")).toBe(
      "/data/assets",
    );
  });

  it("允许针对证券主数据调整主操作文案", () => {
    render(
      <DataRecoveryActionGroup
        groupLabel="证券主数据恢复路径"
        primaryLabel="同步证券主数据"
      />,
    );

    expect(screen.getByRole("link", { name: "同步证券主数据" }).getAttribute("href")).toBe(
      "/data/sources",
    );
    expect(screen.getByRole("link", { name: "查看标准数据" }).getAttribute("href")).toBe(
      "/data/assets",
    );
  });
});
