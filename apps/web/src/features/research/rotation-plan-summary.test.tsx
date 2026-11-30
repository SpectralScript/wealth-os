import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import type { RotationStudyDetail } from "@/lib/api/research-judgments";

import { SectorRotationDetail } from "./rotation-plan-summary";

it("显示历史 ETF 映射、缓冲复核以及来源撤回后的状态", () => {
  const snapshot = { session: 5, trade_date: "2026-11-23", as_of: "2026-11-23T18:00:00+08:00", scope: "industry" as const,
    benchmark: { code: "BM", known_at: "2026-11-23T16:00:00+08:00" }, sectors: [], products: [] };
  const study: RotationStudyDetail = {
    plan: { evidence_id: "demo", primary_version: "B-V6", snapshot, policy: { entry_count: 3, exit_rank: 5, rebalance_sessions: 5 } },
    review: { version: "B-V6", trade_date: snapshot.trade_date, scope: "industry", evidence_id: "demo",
      state: "source_unavailable", candidate_count: 0, holding_count: 1 },
    result: {
      engine_version: "sample", trade_date: snapshot.trade_date, scope: "industry", benchmark: "BM",
      versions: [{ version: "B-V6", state: "research", market_veto: false, rebalance_due: true,
        sectors: [{ code: "S", name: "样本行业", index: "IDX", rank: 4, score: 0.65, slope20: 0.001,
          absolute_log20: 0.09, relative_log20: 0.07, relative_log60: 0.05, blockers: [], groups: { breadth: 0.8 } }],
        holdings: [{ symbol: "512000.SH", state: "buffer", reasons: [] }], targets: { "512000.SH": 1 } }],
      products: [{ symbol: "512000.SH", name: "样本基金", index: "TRACK", sector: "S", exposure_group: "G",
        blockers: ["premium"], amount20: 35000000, tracking_error: 0.015, premium: 0.025 }],
    },
  };
  render(<SectorRotationDetail study={study} />);
  expect(screen.getByRole("combobox", { name: "对照版本" }).textContent).toContain("SB-V06");
  expect(screen.getByText("保留在缓冲区")).toBeTruthy();
  expect(screen.getByText("TRACK")).toBeTruthy();
  expect(screen.getByText("折溢价异常")).toBeTruthy();
  expect(screen.getByText(/来源当前不可用/)).toBeTruthy();
});
