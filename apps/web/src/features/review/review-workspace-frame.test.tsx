import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ReviewInfoTile, ReviewMetric, ReviewStatusTile } from "./review-workspace-frame";

describe("ReviewWorkspaceFrame", () => {
  it("提供复盘工作台统一的指标、信息和状态块", () => {
    render(
      <div>
        <ReviewMetric label="本期收益率" value="2.00%" />
        <ReviewMetric label="待闭环改进" status="2" tone="degraded" value={2} />
        <ReviewInfoTile detail="最近绩效日 2026-06-03" label="绩效覆盖" value="已生成" />
        <ReviewStatusTile
          detail="还有 2 个改进动作需要跟进"
          label="闭环状态"
          status="待处理"
          tone="degraded"
        />
      </div>,
    );

    expect(screen.getByText("本期收益率")).toBeTruthy();
    expect(screen.getByText("2.00%")).toBeTruthy();
    expect(screen.getByText("待闭环改进")).toBeTruthy();
    expect(screen.getAllByText("2")).toHaveLength(2);
    expect(screen.getByText("绩效覆盖")).toBeTruthy();
    expect(screen.getByText("最近绩效日 2026-06-03")).toBeTruthy();
    expect(screen.getByText("闭环状态")).toBeTruthy();
    expect(screen.getByText("待处理")).toBeTruthy();
    expect(screen.getByText("还有 2 个改进动作需要跟进")).toBeTruthy();
  });
});
