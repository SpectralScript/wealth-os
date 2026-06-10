import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DataMetric, DataSection, DataWorkspaceFrame } from "./data-workspace-frame";

describe("DataWorkspaceFrame", () => {
  it("提供数据中心统一的工作台框架和指标块", () => {
    render(
      <DataWorkspaceFrame description="先确认数据可信，再推进研究和交易。" title="数据项管理">
        <DataSection description="仅展示会影响投资决策的数据项。" title="指标摘要">
          <DataMetric detail="含主源、质量和同步状态" label="数据项" value={80} />
        </DataSection>
      </DataWorkspaceFrame>,
    );

    expect(screen.getByTestId("data-workspace-card")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "数据项管理" })).toBeTruthy();
    expect(screen.getByText("先确认数据可信，再推进研究和交易。")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "指标摘要" })).toBeTruthy();
    expect(screen.getByText("仅展示会影响投资决策的数据项。")).toBeTruthy();
    expect(screen.getByText("数据项")).toBeTruthy();
    expect(screen.getByText("80")).toBeTruthy();
    expect(screen.getByText("含主源、质量和同步状态")).toBeTruthy();
  });

  it("数据指标块支持展示运行状态徽标", () => {
    render(
      <DataSection title="运行摘要">
        <DataMetric label="待处置失败" status="2" tone="failed" value={2} />
      </DataSection>,
    );

    expect(screen.getByText("待处置失败")).toBeTruthy();
    const values = screen.getAllByText("2");
    expect(values).toHaveLength(2);
    expect(values.some((value) => value.closest("div")?.className.includes("bg-muted/20"))).toBe(
      true,
    );
  });
});
