import { act, render, screen } from "@testing-library/react";
import { getInstanceByDom, setPlatformAPI } from "echarts/core";
import { expect, it, vi } from "vitest";

import { MarketBreadthChart } from "./market-breadth-chart";

const dates = ["2026-11-24", "2026-11-25", "2026-11-26"];
const benchmark = { name: "中证全指", values: [1000, 1010, 1005] };
const lines = [{ name: "B20", color: "--chart-2" as const, values: [30, 60, 45], unit: "%" as const }];

it("悬浮时更新交易日读数并保留原有走势", ({ onTestFinished }) => {
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(700);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  setPlatformAPI({ measureText: (text) => ({ width: text.length * 8 }) });
  const theme = document.createElement("style");
  theme.textContent = '[role="region"] { --primary: 211 78% 41%; --chart-2: 174 71% 29%; --border: 210 24% 90%; --muted-foreground: 220 10% 42%; }';
  document.head.append(theme);
  onTestFinished(() => {
    theme.remove();
    vi.restoreAllMocks();
  });
  const onDate = vi.fn();
  const props = { dates, benchmark, lines, fixedRatio: true, separateChange: false, onDate };
  render(<MarketBreadthChart {...props} />);
  const node = screen.getByRole("region", { name: "市场广度与基准联动图" });
  const chart = getInstanceByDom(node)!;
  const linePath = node.querySelector('path[stroke^="hsl(174"]')?.getAttribute("d");
  const findStroke = (geometry: string | null | undefined) => [...node.querySelectorAll("path")]
    .find((path) => path.getAttribute("d") === geometry)?.getAttribute("stroke");
  expect(linePath).toBeTruthy();
  const benchmarkPath = node.querySelector('path[stroke^="hsl(211"]')!.getAttribute("d");
  expect(benchmarkPath).toBeTruthy();

  function movePointer(x: number, y: number, trigger = "mousemove") {
    act(() => {
      chart.dispatchAction({ type: "updateAxisPointer", currTrigger: trigger, x, y });
      chart.getZr().animation.update();
      chart.getZr().flush();
    });
    expect(findStroke(linePath) ?? "").toMatch(/^(hsl|rgb|#)/);
    expect(findStroke(benchmarkPath) ?? "").toMatch(/^(hsl|rgb|#)/);
  }

  movePointer(170, 70);
  expect(onDate).toHaveBeenLastCalledWith(dates[0]);
  expect(node.textContent).toContain("30.00%");
  movePointer(355, 250);
  expect(onDate).toHaveBeenLastCalledWith(dates[1]);
  expect(node.textContent).toContain("60.00%");
  movePointer(0, 0, "leave");
});
