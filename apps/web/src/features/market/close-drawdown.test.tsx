import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { CloseDrawdown, closeDrawdown } from "./close-drawdown";

const rows = (...values: (number | null)[]) => values.map((close, i) => ({ trade_date: `2026-03-0${i + 1}`, close }));

it("最大回撤只比较谷底之前的峰值，定位到首次收复，空值不补零", () => {
  const points = rows(60, 100, null, 75, 90, 100, 140);
  expect(closeDrawdown(points)).toMatchObject({ depth: -0.25, start: 1, trough: 3, recovered: 5, count: 6 });
  const select = vi.fn();
  render(<CloseDrawdown rows={points} onSelect={select} />);
  fireEvent.click(screen.getByRole("button", { name: /谷底/ }));
  expect(select).toHaveBeenCalledWith("2026-03-04");
});

it("更深回撤替代已收复的早期回撤，上升或持平时不标记谷底", () => {
  expect(closeDrawdown(rows(100, 85, 120, 60, 110))).toMatchObject({ depth: -0.5, start: 2, trough: 3, recovered: -1 });
  expect(closeDrawdown(rows(1, 1, 2))).toMatchObject({ depth: 0, trough: -1 });
  expect(closeDrawdown(rows(null, 0, NaN, 2)).count).toBe(1);
});
