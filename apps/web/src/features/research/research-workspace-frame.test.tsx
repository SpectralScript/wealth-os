import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ResearchInfoTile, ResearchMetric, ResearchStatusTile } from "./research-workspace-frame";

describe("ResearchWorkspaceFrame", () => {
  it("提供研究工作台统一的指标、信息和状态块", () => {
    render(
      <div>
        <ResearchMetric detail="核心观察池" label="候选标的" value={8} />
        <ResearchMetric label="活跃信号" status="3" tone="degraded" value={3} />
        <ResearchInfoTile detail="CN / SSE" label="当前标的" value="600000.SS" />
        <ResearchStatusTile
          detail="最新交易日 2026-06-03"
          label="数据新鲜度"
          status="数据正常"
          tone="ok"
        />
      </div>,
    );

    expect(screen.getByText("候选标的")).toBeTruthy();
    expect(screen.getByText("8")).toBeTruthy();
    expect(screen.getByText("核心观察池")).toBeTruthy();
    expect(screen.getByText("活跃信号")).toBeTruthy();
    expect(screen.getAllByText("3")).toHaveLength(2);
    expect(screen.getByText("当前标的")).toBeTruthy();
    expect(screen.getByText("600000.SS")).toBeTruthy();
    expect(screen.getByText("数据新鲜度")).toBeTruthy();
    expect(screen.getByText("数据正常")).toBeTruthy();
    expect(screen.getByText("最新交易日 2026-06-03")).toBeTruthy();
  });
});
