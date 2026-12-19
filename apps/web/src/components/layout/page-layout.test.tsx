import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { CardGrid, WorkspaceGroup, WorkspaceSplit } from "./page-layout";
import { WorkspaceMetric, WorkspaceSection } from "./workspace-panel";

it("同一任务的分区共享一个外框，保留标题、锚点和条件内容", () => {
  function Example({ show }: { show: boolean }) {
    return <WorkspaceGroup aria-label="持仓与成本">
      <Card id="positions"><CardHeading title="持仓" /></Card>
      {show && <Card><CardHeading title="成本批次" /></Card>}
    </WorkspaceGroup>;
  }
  const { rerender } = render(<Example show />);
  const group = screen.getByRole("region", { name: "持仓与成本" });
  expect(group.dataset.workspaceGroup).toBe("stack");
  expect(group.firstElementChild?.id).toBe("positions");
  expect(within(group).getAllByRole("heading", { level: 3 })).toHaveLength(2);
  rerender(<Example show={false} />);
  expect(group.children).toHaveLength(1);
});

it("并排对照在同一区域内排列，列表与详情仍有独立边界", () => {
  render(<WorkspaceSplit>
    <CardGrid aria-label="收益对照" className="lg:grid-cols-2">
      <Card><CardContent>策略</CardContent></Card>
      <Card><CardContent>基准</CardContent></Card>
    </CardGrid>
    <WorkspaceSection title="明细"><WorkspaceMetric label="持仓" value={0} /></WorkspaceSection>
  </WorkspaceSplit>);
  const grid = screen.getByRole("region", { name: "收益对照" });
  expect(grid.dataset.workspaceGroup).toBe("grid");
  expect(grid.firstElementChild?.classList.contains("lg:grid-cols-2")).toBe(true);
  expect(grid.firstElementChild?.children).toHaveLength(2);
  expect(screen.getByText("持仓").closest("[data-workspace-fact]")).toBeTruthy();
  expect(screen.getByText("明细").closest("[data-workspace-group]")).toBeNull();
});

it("主辅布局与嵌入式字段组共用分栏规则，嵌入时不增加卡片外框", () => {
  render(<>
    <CardGrid layout="aside" aria-label="分析与操作">
      <Card>分析</Card><Card>操作</Card>
    </CardGrid>
    <CardGrid layout="fields" embedded aria-label="预算条件">
      <Card>行业</Card><Card>币种</Card>
    </CardGrid>
  </>);
  const primary = screen.getByRole("region", { name: "分析与操作" });
  const fields = screen.getByRole("region", { name: "预算条件" });
  expect(primary.dataset.slot).toBe("card");
  expect(primary.firstElementChild?.getAttribute("data-grid-layout")).toBe("aside");
  expect(fields.dataset.slot).toBeUndefined();
  expect(fields.firstElementChild?.getAttribute("data-grid-layout")).toBe("fields");
});
