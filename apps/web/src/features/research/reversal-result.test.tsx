import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { ReversalStudyDetail } from "@/lib/api/research-judgments";

import { ReversalCandidates, ReversalTimeline } from "./reversal-result";

it("把已核实的原始澄清与未经核实的传闻分别呈现在时间线上", () => {
  const base = {
    event_id: "E2-样本", symbol: "600000.SH", occurred_at: "2026-08-14T09:30:00+08:00",
    known_at: "2026-08-14T10:00:00+08:00", impact_sessions: null, rationale: "仅登记发生时间。",
  };
  render(<ReversalTimeline projectId="project" events={[
    { ...base, kind: "rumor", verified: false, evidence_id: "source-rumor" },
    { ...base, known_at: "2026-08-17T10:00:00+08:00", kind: "clarified_information",
      verified: true, evidence_id: "source-filing", impact_sessions: 4, rationale: "已核对澄清原件。" },
  ]} />);
  const timeline = within(screen.getByRole("table", { name: "事件与事前判断" }));
  expect(timeline.getByText("待核实")).toBeTruthy();
  expect(timeline.getByText("已核实")).toBeTruthy();
  expect(timeline.getByText("预计影响 4 个交易日")).toBeTruthy();
  expect(timeline.getAllByRole("link", { name: "核对来源" })[1].getAttribute("href")).toContain("source-filing");
});

it("到期仍缺事前证据的尾部样本显示确认窗结束", () => {
  const result = {
    engine_version: "sample", scope: "E2", formed_on: "2026-08-18", as_of: "2026-08-24T18:00:00+08:00",
    benchmark: "BM", holding_windows: [3, 5, 10],
    stocks: [{ symbol: "600000.SH", name: "合成股票", sector: "I", close: 9, previous_high3: 10,
      residual_today: 0.01, residual_previous: 0.002, sector_return5: 0.01, sector_return20: 0.03,
      event_id: null, state: "expired", signals: [], decisions: { full: false }, model: null,
      gates: { systemic: true, eligible: true, event_review: false },
      scores: { day_10: { window: 10, skip: 0, raw: -0.11, cumulative_residual: -0.22, rr: 3.2,
        raw_rank: 1, residual_rank: 1, universe: 10, raw_tail: true, residual_tail: true } },
    }],
  } satisfies ReversalStudyDetail["result"];
  render(<ReversalCandidates result={result} confirmationComplete />);
  expect(screen.getByText("确认窗已结束")).toBeTruthy();
  expect(screen.getByText("事前事件审核 · 未通过")).toBeTruthy();
});
