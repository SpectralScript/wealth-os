import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { ContentLayout } from "./content-layout";
import { SummaryTable } from "./summary-table";
import { Card, CardContent, CardHeading } from "./card";
import { Fact, FactGrid } from "./fact-grid";

it("卡片正文保留原有无布局模式，详情列表支持数据和组合两种方式", () => {
  const { container } = render(
    <Card>
      <CardContent>
        <FactGrid facts={[{ label: "市场", value: "沪市" }]} />
      </CardContent>
      <CardContent layout="stack" spacing="compact">
        <FactGrid columns={2} aria-label="持仓明细">
          <Fact label="持仓数量" value={0} />
        </FactGrid>
      </CardContent>
    </Card>,
  );
  const [plain, stack] = container.querySelectorAll('[data-slot="card-content"]');
  expect(plain.classList.contains("flex")).toBe(false);
  expect(stack.classList.contains("gap-3")).toBe(true);
  expect(stack.hasAttribute("spacing")).toBe(false);
  expect(screen.getByLabelText("持仓明细").tagName).toBe("DL");
  expect(screen.getByText("0").tagName).toBe("DD");
  expect(screen.getByText("沪市").tagName).toBe("DD");
});

it("卡片标题保留目录层级，操作与说明彼此独立", () => {
  render(<Card>
    <CardHeading level={2} title="组合绩效" description="以账户净值计算" actions={<a href="/home">工作台</a>} />
    <CardContent layout="pair"><ContentLayout spacing="tight">当日净值</ContentLayout></CardContent>
  </Card>);
  expect(screen.getByRole("heading", { name: "组合绩效", level: 2 }).closest("[data-layout]")?.getAttribute("data-layout")).toBe("toolbar");
  expect(screen.getByRole("link", { name: "工作台" })).toBeTruthy();
  expect(screen.getByText("当日净值").getAttribute("data-spacing")).toBe("tight");
  expect(screen.getByText("当日净值").parentElement?.classList.contains("sm:grid-cols-2")).toBe(true);
});

it("摘要表的数值表头和内容对齐，零值与缺失值分开显示", () => {
  render(<SummaryTable title="每日归因" headers={["归因项", "贡献"]} rows={[["行业", 0], ["风格", null]]} numeric={[1]} />);
  const table = screen.getByRole("table", { name: "每日归因" });
  const column = within(table).getByRole("columnheader", { name: "贡献" });
  expect(column.getAttribute("scope")).toBe("col");
  expect(column.classList.contains("text-right")).toBe(true);
  expect(within(table).getByText("0").classList.contains("text-right")).toBe(true);
  expect(within(table).getByText("—")).toBeTruthy();
});
