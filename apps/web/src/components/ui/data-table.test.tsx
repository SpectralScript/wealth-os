import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { DataTable } from "./data-table";
import { TableCell, TableRow } from "./table";

it("先对全部行进行数值排序再分页，任一方向的缺失值都在末尾", () => {
  const rows = [{ name: "缺失项", value: null }, ...Array.from({ length: 32 }, (_, index) => ({
    name: `样本 ${index + 1}`, value: index + 1,
  }))];
  const { rerender } = render(<Result rows={rows} />);
  const table = within(screen.getByRole("table", { name: "样本" }));
  const pager = within(screen.getByRole("navigation", { name: "样本分页" }));
  expect(table.getByText("缺失项")).toBeVisible();
  fireEvent.click(pager.getByRole("button", { name: "下一页" }));
  expect(table.getByText("样本 10")).toBeVisible();

  const value = table.getByRole("button", { name: "数值" });
  fireEvent.click(value);
  expect(table.getByRole("columnheader", { name: "数值" })).toHaveAttribute("aria-sort", "ascending");
  expect(pager.getByRole("button", { name: "首页" })).toBeDisabled();
  expect(table.getAllByRole("row")[1]).toHaveTextContent("样本 1");
  fireEvent.click(value);
  expect(table.getAllByRole("row")[1]).toHaveTextContent("样本 32");
  expect(table.queryByText("缺失项")).toBeNull();

  const jump = pager.getByRole("spinbutton", { name: "跳转到页码" });
  fireEvent.change(jump, { target: { value: "3" } });
  fireEvent.click(pager.getByRole("button", { name: "跳转" }));
  expect(pager.getByRole("status")).toHaveTextContent("21–30 / 33");
  fireEvent.click(pager.getByRole("button", { name: "末页" }));
  expect(table.getAllByRole("row").at(-1)).toHaveTextContent("缺失项");
  expect(pager.getByRole("button", { name: "下一页" })).toBeDisabled();

  rerender(<Result rows={rows.slice(0, 12)} resetKey="已筛选" />);
  expect(pager.getByRole("status")).toHaveTextContent("1–10 / 12");
  expect(table.getAllByRole("row")[1]).toHaveTextContent("样本 11");
});

it("服务端分页保留返回的整页，并将列排序和页码变化交给调用方", () => {
  const onSortChange = vi.fn();
  const onPageChange = vi.fn();
  render(<DataTable aria-label="远程样本" rows={[9, 12]} pageSize={2} pageIndex={1}
    onPageChange={onPageChange}
    columns={[{ id: "value", label: "数值", firstDirection: "descending" }]}
    serverPage={{ total: 6, sort: { column: "value", direction: "descending" }, onSortChange }}>
    {shown => shown.map(row => <TableRow key={row}><TableCell>{row}</TableCell></TableRow>)}
  </DataTable>);
  const table = within(screen.getByRole("table", { name: "远程样本" }));
  const pager = within(screen.getByRole("navigation", { name: "远程样本分页" }));
  expect(table.getAllByRole("cell").map(cell => cell.textContent)).toEqual(["9", "12"]);
  expect(pager.getByRole("status")).toHaveTextContent("3–4 / 6");
  fireEvent.click(pager.getByRole("button", { name: "末页" }));
  expect(onPageChange).toHaveBeenLastCalledWith(2);
  fireEvent.click(table.getByRole("button", { name: "数值" }));
  expect(onSortChange).toHaveBeenCalledWith({ column: "value", direction: "ascending" });
  expect(onPageChange).toHaveBeenLastCalledWith(0);
});

it("服务端未提供排序时保留返回顺序并支持翻页", () => {
  const onPageChange = vi.fn();
  render(<DataTable aria-label="异动样本" rows={[12, 9]} pageSize={2} pageIndex={1}
    onPageChange={onPageChange}
    columns={[{ id: "value", label: "数值", value: row => row }]}
    serverPage={{ total: 6 }}>
    {shown => shown.map(row => <TableRow key={row}><TableCell>{row}</TableCell></TableRow>)}
  </DataTable>);
  const table = within(screen.getByRole("table", { name: "异动样本" }));
  const pager = within(screen.getByRole("navigation", { name: "异动样本分页" }));
  expect(table.queryByRole("button", { name: "数值" })).toBeNull();
  expect(table.getAllByRole("cell").map(cell => cell.textContent)).toEqual(["12", "9"]);
  fireEvent.click(pager.getByRole("button", { name: "下一页" }));
  expect(onPageChange).toHaveBeenCalledWith(2);
});

function Result({ rows, resetKey }: { rows: { name: string; value: number | null }[]; resetKey?: string }) {
  return <DataTable aria-label="样本" rows={rows} pageSize={10} resetKey={resetKey} columns={[
    { label: "名称", value: row => row.name },
    { label: "数值", value: row => row.value },
  ]}>
    {shown => shown.map(row => <TableRow key={row.name}><TableCell>{row.name}</TableCell><TableCell>{row.value}</TableCell></TableRow>)}
  </DataTable>;
}

it("只在表格横向溢出时提供翻列控件，滚到末端后停用右移", () => {
  render(<Result rows={[{ name: "样本", value: 1 }]} />);
  const region = screen.getByRole("table", { name: "样本" }).parentElement!;
  expect(screen.queryByRole("button", { name: "向右查看列" })).toBeNull();
  Object.defineProperties(region, {
    clientWidth: { configurable: true, value: 300 },
    scrollWidth: { value: 600 },
  });
  fireEvent.scroll(region);
  expect(screen.getByRole("button", { name: "向左查看列" })).toBeDisabled();
  const right = screen.getByRole("button", { name: "向右查看列" });
  expect(right).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "跳到末列" }));
  expect(region.scrollLeft).toBe(300);
  fireEvent.keyDown(region, { key: "Home" });
  expect(region.scrollLeft).toBe(0);
  fireEvent.keyDown(screen.getByRole("cell", { name: "样本" }), { key: "End" });
  expect(region.scrollLeft).toBe(0);
  fireEvent.keyDown(region, { key: "End" });
  expect(region.scrollLeft).toBe(300);
  fireEvent.scroll(region);
  expect(right).toBeDisabled();
  Object.defineProperty(region, "clientWidth", { value: 600 });
  fireEvent.scroll(region);
  expect(screen.queryByRole("button", { name: "向右查看列" })).toBeNull();
});
