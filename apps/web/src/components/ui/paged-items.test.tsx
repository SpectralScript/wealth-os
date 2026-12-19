import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { PagedItems } from "./paged-items";
import { SummaryTable } from "./summary-table";

function Records({ label, count }: { label: string; count: number }) {
  return <PagedItems label={label} items={Array.from({ length: count }, (_, i) => i + 1)} size={2}>
    {(items) => items.map((n) => <span key={n}>{label}{n}</span>)}
  </PagedItems>;
}

it("同一页的标的组独立翻页，键盘焦点返回本组，结果缩减后回到有效范围", () => {
  const { rerender } = render(<><Records label="研究" count={5} /><Records label="观察" count={3} /></>);
  const pager = screen.getByRole("navigation", { name: "研究分页" });
  fireEvent.click(within(pager).getByRole("button", { name: "下一页" }));
  expect(document.activeElement).toBe(screen.getByRole("group", { name: "研究" }));
  expect(screen.getByText("研究3")).toBeTruthy();
  expect(screen.getByText("观察1")).toBeTruthy();
  fireEvent.click(within(pager).getByRole("button", { name: "下一页" }));
  expect(within(pager).getByText("5–5 / 5 条")).toBeTruthy();
  rerender(<><Records label="研究" count={1} /><Records label="观察" count={3} /></>);
  expect(screen.queryByRole("navigation", { name: "研究分页" })).toBeNull();
  expect(screen.getByText("研究1")).toBeTruthy();
});

it("摘要表默认显示十条，末页保留表头、零值和缺失值", () => {
  render(<SummaryTable title="成交" headers={["数量", "价格"]} rows={Array.from({ length: 11 }, () => [0, null])} />);
  expect(screen.getAllByRole("row")).toHaveLength(11);
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  expect(screen.getByRole("columnheader", { name: "数量" })).toBeTruthy();
  expect(screen.getByText("0")).toBeTruthy();
  expect(screen.getByText("—")).toBeTruthy();
});

it("跨页对照使用完整序列的位置匹配两组记录", () => {
  const other = ["甲", "乙", "丙"];
  render(<PagedItems label="会话" items={[1, 2, 3]} size={2}>
    {(visible, offset) => visible.map((item, index) => <span key={item}>{item}{other[offset + index]}</span>)}
  </PagedItems>);
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  expect(screen.getByText("3丙")).toBeTruthy();
});
