import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SettingsInfoTile, SettingsMetric, SettingsStatusTile } from "./settings-workspace-frame";

describe("SettingsWorkspaceFrame", () => {
  it("提供设置工作台统一的指标、信息和状态块", () => {
    render(
      <div>
        <SettingsMetric label="运行事项" status="1" tone="degraded" value={1} />
        <SettingsInfoTile detail="仅用于审计展示" label="当前用户" value="设置管理员" />
        <SettingsStatusTile
          detail="实盘权限启用前必须确认安全边界"
          label="交易接入"
          status="待核验"
          tone="degraded"
        />
      </div>,
    );

    expect(screen.getByText("运行事项")).toBeTruthy();
    expect(screen.getAllByText("1")).toHaveLength(2);
    expect(screen.getByText("当前用户")).toBeTruthy();
    expect(screen.getByText("设置管理员")).toBeTruthy();
    expect(screen.getByText("交易接入")).toBeTruthy();
    expect(screen.getByText("待核验")).toBeTruthy();
    expect(screen.getByText("实盘权限启用前必须确认安全边界")).toBeTruthy();
  });
});
