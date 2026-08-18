import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EvidenceList } from "./evidence-list";

describe("EvidenceList", () => {
  it("以统一键值块展示证据项", () => {
    render(
      <EvidenceList
        items={[
          { label: "交易日期", value: "2026-05-16" },
          { label: "来源接口", value: "tushare.daily" },
        ]}
        title="运行参数"
      />,
    );

    expect(screen.getByText("运行参数")).toBeTruthy();
    expect(screen.getByText("交易日期")).toBeTruthy();
    expect(screen.getByText("2026-05-16")).toBeTruthy();
    expect(screen.getByText("来源接口")).toBeTruthy();
    expect(screen.getByText("tushare.daily")).toBeTruthy();
  });

  it("没有证据项时展示空状态说明", () => {
    render(<EvidenceList emptyDescription="暂无检查证据" items={[]} title="风控证据" />);

    expect(screen.getByText("风控证据")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "暂无证据记录" })).toBeTruthy();
    expect(screen.getByText("暂无检查证据")).toBeTruthy();
  });

  it("支持业务页面配置空状态标题", () => {
    render(
      <EvidenceList
        emptyDescription="运行完成后会展示接口参数、数据血缘和采集范围。"
        emptyTitle="暂无运行参数"
        items={[]}
        title="运行参数"
      />,
    );

    expect(screen.getByRole("heading", { name: "暂无运行参数" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "暂无证据记录" })).toBeNull();
    expect(screen.getByText("运行完成后会展示接口参数、数据血缘和采集范围。")).toBeTruthy();
  });

  it("空证据项可以提供业务恢复入口", () => {
    const emptyRecoveryProps = {
      emptyActionItems: [
        { href: "/decisions/proposals", label: "查看投资决策" },
        { href: "/data/sources", label: "检查同步任务", variant: "outline" as const },
      ],
      emptyActionsLabel: "风控证据恢复路径",
    };

    render(
      <EvidenceList
        emptyDescription="风险检查缺少证据时，需要回到交易计划或同步任务补齐依据。"
        emptyTitle="暂无风控证据"
        items={[]}
        title="风控证据"
        {...emptyRecoveryProps}
      />,
    );

    const recoveryActions = screen.getByRole("group", { name: "风控证据恢复路径" });
    expect(
      within(recoveryActions).getByRole("link", { name: "查看投资决策" }).getAttribute("href"),
    ).toBe("/decisions/proposals");
    expect(
      within(recoveryActions).getByRole("link", { name: "检查同步任务" }).getAttribute("href"),
    ).toBe("/data/sources");
  });

  it("支持业务页面传入多列网格布局", () => {
    render(
      <EvidenceList
        gridClassName="sm:grid-cols-2 lg:grid-cols-4"
        items={[{ label: "成交金额", value: "1,000.00 CNY" }]}
      />,
    );

    expect(screen.getByText("成交金额").closest("dl")?.className).toContain("lg:grid-cols-4");
  });
});
