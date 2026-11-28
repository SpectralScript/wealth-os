import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { RecoveryStudyDetail } from "@/lib/api/research-judgments";

import { RecoveryEpisodes } from "./recovery-episodes";

it("分别展示修复确认、待到期反馈和后续失效", () => {
  const latest = {
    day: "2026-10-13", cutoff: "2026-10-13T18:00:00+08:00", close: 83, low: 82.5,
    drawdown60: 0.17, percentile: 0.91, breadth20: 0.34, breadth_change5: 0.12, new_low20: 0.11,
    new_low_change5: -0.20, advance_ratio: 0.55, index_return: 0.025, previous_high5: 82,
    slope60: -0.005, limit_down_ratio: null, limit_down_change5: null, samples: null,
    systemic_veto: false, local_veto: false, review_passed: true, gates: {},
  };
  const event = {
    origin: "2026-10-08", phase: "PH2", state: "confirmed", exhaustion_on: "2026-10-12",
    confirmation_on: latest.day, continuation_on: null, repair_low: 75, failure_on: null,
    failure_reasons: [], signals: [{ variant: "full_confirmation", formed_at: latest.cutoff,
      earliest_open: "2026-10-14T09:30:00+08:00", symbol: "512800.SH" }],
    feedback: [{ horizon: 2, day: null, index_return: null, breadth_change: null, new_low_change: null, continued: null }],
    unavailable_variants: [],
  } satisfies RecoveryStudyDetail["result"]["episodes"][number];
  const result = {
    engine_version: "sample", scope: "D2", index: "IDX", name: "合成行业",
    as_of: latest.cutoff, latest, observations: [latest], episodes: [event], repair_controls: [],
    instruments: [], holding_windows: [5, 10, 20], feedback_windows: [2, 3],
  } satisfies RecoveryStudyDetail["result"];
  const { rerender } = render(<RecoveryEpisodes result={result} />);
  const table = within(screen.getByRole("table", { name: "超跌修复事件" }));
  expect(table.getByText("已确认")).toBeTruthy();
  expect(table.getByText("512800.SH")).toBeTruthy();
  expect(table.getByText(/2 日 · 待齐/)).toBeTruthy();
  rerender(<RecoveryEpisodes result={{ ...result, episodes: [{
    ...event, state: "failed", failure_on: "2026-10-16", failure_reasons: ["repair_low_broken", "breadth_deteriorated"],
  }] }} />);
  expect(table.getByText("修复失效")).toBeTruthy();
  expect(table.getByText(/跌破修复低点、广度重新恶化/)).toBeTruthy();
});
