import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SettingsConnectionsPanel } from "./settings-connections-panel";

describe("设置连接中心", () => {
  it("只开放已有数据源入口并明确后续连接边界", () => {
    render(<SettingsConnectionsPanel />);

    expect(screen.getByRole("link", { name: "管理外部数据源" }).getAttribute("href")).toBe(
      "/data/sources",
    );
    expect(screen.getByText("Zotero 与 Obsidian")).toBeTruthy();
    expect(screen.getByText("AI 与工具连接")).toBeTruthy();
    expect(screen.getAllByText("后续接入")).toHaveLength(2);
    expect(screen.queryByText("券商连接")).toBeNull();
  });
});
