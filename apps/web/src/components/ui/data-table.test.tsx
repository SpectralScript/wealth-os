import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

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

function Result({ rows, resetKey }: { rows: { name: string; value: number | null }[]; resetKey?: string }) {
  return <DataTable aria-label="样本" rows={rows} pageSize={10} resetKey={resetKey} columns={[
    { label: "名称", value: row => row.name },
    { label: "数值", value: row => row.value },
  ]}>
    {shown => shown.map(row => <TableRow key={row.name}><TableCell>{row.name}</TableCell><TableCell>{row.value}</TableCell></TableRow>)}
  </DataTable>;
}
