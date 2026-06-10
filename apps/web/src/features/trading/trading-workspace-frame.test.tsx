import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Button } from "@/components/ui/button";

import {
  TradingInfoTile,
  TradingMetric,
  TradingStatusTile,
  TradingWorkspaceFrame,
} from "./trading-workspace-frame";

describe("TradingWorkspaceFrame", () => {
  it("提供交易工作台统一的指标、信息和状态块", () => {
    render(
      <div>
        <TradingMetric detail="含预警和阻断计划" label="待检查计划" status="2" tone="degraded" value={2} />
        <TradingInfoTile detail="模拟盘" label="交易模式" value="人工确认" />
        <TradingStatusTile
          detail="所有下单动作必须先完成预检查"
          label="风控状态"
          status="需要检查"
          tone="degraded"
        />
      </div>,
    );

    expect(screen.getByText("待检查计划")).toBeTruthy();
    expect(screen.getAllByText("2")).toHaveLength(2);
    expect(screen.getByText("含预警和阻断计划")).toBeTruthy();
    expect(screen.getByText("交易模式")).toBeTruthy();
    expect(screen.getByText("人工确认")).toBeTruthy();
    expect(screen.getByText("风控状态")).toBeTruthy();
    expect(screen.getByText("需要检查")).toBeTruthy();
    expect(screen.getByText("所有下单动作必须先完成预检查")).toBeTruthy();
  });

  it("把交易范围控件暴露为可识别的筛选区域", () => {
    render(
      <TradingWorkspaceFrame
        controls={<Button type="button">切换范围</Button>}
        description="按账户、组合和交易日过滤交易工作区。"
        title="交易概览"
      >
        <p>交易内容</p>
      </TradingWorkspaceFrame>,
    );

    expect(screen.getByRole("group", { name: "交易范围筛选" })).toBeTruthy();
  });
});
