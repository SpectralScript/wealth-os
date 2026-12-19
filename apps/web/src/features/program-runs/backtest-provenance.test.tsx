import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchBacktestProvenance } from "@/lib/api/program-runs";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { BacktestProvenance } from "./backtest-provenance";

vi.mock("@/lib/api/program-runs", () => ({ fetchBacktestProvenance: vi.fn() }));

it("按需读取冻结版本链，保留合成回放和缺失的组成项证据", async () => {
  const code = {
    environment_hash: "environment", execution_environment_id: "frozen", source_commit: "commit",
    source_tree_sha256: "tree", adapter_hash: "adapter", wealth_quant_version: "0.2.0",
  };
  const asOf = "2026-11-25T12:00:00Z";
  const result: OpenApiSchemas["BacktestProvenanceRead"] = {
    run_id: "replay-run", source_run_id: "strategy-run", technical_run_id: "technical-run",
    signal_id: "signal", source_record_hash: "source", source_artifact_hash: "source-artifact",
    request_hash: "request", result_hash: "result", artifact_hash: "artifact",
    ledger_report_hash: "ledger", code, validation_split: "not_applicable",
    strategy: {
      id: "strategy", revision: 3, name: "趋势研究", version: "1.0.0", artifact_id: "strategy-artifact",
      implementation_hash: "implementation", snapshot_hash: "strategy-snapshot", logical_time: asOf,
      random_seed: 17, parameters: { lookback: 35 }, code,
    },
    datasets: [{
      slot: "market", name: "样本数据", dataset_id: "data", snapshot_id: "snapshot",
      configuration_id: "input", configuration_hash: "input-hash", as_of: asOf,
      start: "2026-10-20", end: "2026-11-25", source_versions: [], input_versions: [], components: null,
    }],
    market: {
      policy: "synthetic_sse_main_v1", asset_id: "600000.SH", first_session: "2026-11-26",
      last_session: "2026-11-27", dataset_id: "market", price_version: "price",
      market_snapshot_hash: "market-snapshot", archive: null, session_rule_hash: null,
    },
    execution: {
      schema_version: "1", policy_hash: "policy", scenario_hash: "scenario",
      rule_book_hash: "rules", rules_known_at: asOf, assumptions_hash: "assumptions",
      maximum_volume_participation: "0.1", slippage_bps: "0",
      impact_coefficient_bps: "0", maximum_impact_bps: "0", fees: [], additional_delay_sessions: 1, random_seed: 0,
    },
  };
  vi.mocked(fetchBacktestProvenance).mockResolvedValue(result);
  const client = new QueryClient();
  render(<QueryClientProvider client={client}>
    <BacktestProvenance token="token" owner="owner" runId="replay-run" />
  </QueryClientProvider>);
  expect(fetchBacktestProvenance).not.toHaveBeenCalled();
  const disclosure = screen.getByText("回测版本与来源").closest("details")!;
  disclosure.open = true;
  fireEvent(disclosure, new Event("toggle"));
  expect(await screen.findByText("趋势研究 · 1.0.0 · 修订 3")).toBeTruthy();
  expect(screen.getByText(/合成行情 ·/)).toBeTruthy();
  expect(screen.getByRole("button", { name: /600000.SH/ }).getAttribute("aria-haspopup")).toBe("dialog");
  expect(screen.getByText("组成项版本暂时无法读取。")).toBeTruthy();
  expect(screen.getByRole("button", { name: "下载版本与来源" })).toBeTruthy();
});
