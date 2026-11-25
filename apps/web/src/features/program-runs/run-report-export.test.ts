import { beforeEach, expect, it, vi } from "vitest";

import { readRunResult } from "@/lib/api/program-runs";
import { type SavedResult, factorResultContract } from "@/types/program-run";

import { loadRunReportExport, strategyResultContract, validateReportResult } from "./run-report-export";

vi.mock("@/lib/api/program-runs", () => ({ readRunResult: vi.fn() }));

const reference = { artifact_hash: "sha256:artifact", manifest_hash: "sha256:manifest", media_type: "application/json" };
const factor: SavedResult = {
  reference,
  contract: factorResultContract,
  result: {
    contract: factorResultContract,
    input: { dataset_id: "fixed-dataset", parameters: { horizon: 5, direction: 1, groups: 2 } },
    summary: { icir: null, rank_icir: 0, long_short_return: 0.0000001 },
    ic_series: [{ cross_section: "2026-09-01", ic: 0 }],
    group_series: [{ cross_section: "2026-09-01", returns_by_group: { "1": -0.01, "2": 0 } }],
    excluded_sections: { "2026-09-02": "因子值恒定" },
  },
};
const strategy: SavedResult = {
  reference,
  contract: strategyResultContract,
  result: {
    contract: strategyResultContract,
    signals: [{ kind: "target_weights", targets: { "600000.SH": "0.12345678901234567890" } }],
  },
};

beforeEach(() => vi.resetAllMocks());

it("因子下载沿用原契约、冻结口径、零值和空值", async () => {
  vi.mocked(readRunResult).mockResolvedValue(factor);
  const downloaded = await loadRunReportExport("token", "run", "factor.evaluate", factor);
  expect(readRunResult).toHaveBeenCalledWith("token", "run");
  expect(downloaded.filename).toBe("factor-evaluation-run.json");
  expect(downloaded.payload).toMatchObject({
    contract: "wealth-os.factor-evaluation-export/v1", run_id: "run",
    saved_result: factor, conventions: { group_return_unit: "return_fraction", icir: "unannualized" },
  });
});

it("策略下载保留原目标精度，并在每次请求重新验证授权和引用", async () => {
  const download = () => loadRunReportExport("token", "run", "strategy.run", strategy);
  vi.mocked(readRunResult).mockResolvedValueOnce(strategy);
  expect(await download()).toMatchObject({
    filename: "strategy-result-run.json",
    payload: {
      contract: "wealth-os.strategy-result-export/v1", run_id: "run", saved_result: strategy,
      conventions: { target_units: { target_weights: "weight_fraction", target_quantities: "asset_quantity" } },
    },
  });
  vi.mocked(readRunResult).mockRejectedValueOnce(new Error("来源授权已撤回"));
  await expect(download()).rejects.toThrow("来源授权已撤回");
  vi.mocked(readRunResult).mockResolvedValueOnce({ ...strategy, reference: { ...reference, manifest_hash: "changed" } });
  await expect(download()).rejects.toThrow("制品引用已变化");
  expect(readRunResult).toHaveBeenCalledTimes(3);
});

it("报告只接收预期的 JSON 契约与固定引用", async () => {
  expect(() => validateReportResult("strategy.run", reference, factor)).toThrow("报告需要已支持的 JSON 结果");
  expect(() => validateReportResult("strategy.run", reference, {
    ...strategy, reference: { ...reference, media_type: "text/html" },
  })).toThrow("报告需要已支持的 JSON 结果");
  expect(() => validateReportResult("strategy.run", null, strategy)).toThrow("制品引用已变化");
  vi.mocked(readRunResult).mockResolvedValueOnce({ ...strategy, result: { contract: "unknown" } });
  await expect(loadRunReportExport("token", "run", "strategy.run", strategy))
    .rejects.toThrow("报告需要已支持的 JSON 结果");
});
