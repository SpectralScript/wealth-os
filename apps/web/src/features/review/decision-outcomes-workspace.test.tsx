import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { fetchOutcome, fetchOutcomes, previewOutcome, recordOutcome, type OutcomeRead } from "@/lib/api/decision-outcomes";
import { fetchDecision, fetchDecisions, type DecisionRead } from "@/lib/api/investment-decisions";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";

import { DecisionOutcomesWorkspace } from "./decision-outcomes-workspace";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "sample", user: { id: "alice", roles: ["trader"] } }),
}));
vi.mock("@/lib/api/portfolio-opening", () => ({ fetchActualPortfolios: vi.fn(), fetchActualAccounts: vi.fn() }));
vi.mock("@/lib/api/investment-decisions", () => ({ fetchDecision: vi.fn(), fetchDecisions: vi.fn() }));
vi.mock("@/lib/api/decision-outcomes", () => ({
  fetchOutcome: vi.fn(), fetchOutcomes: vi.fn(), previewOutcome: vi.fn(), recordOutcome: vi.fn(),
}));

it("复核版本更新时保留草稿，显式切换并重新预览后才使用新版", async () => {
  const now = "2026-11-25T20:00:00+08:00";
  const decision = {
    id: "decision", proposal_id: "proposal", outcome: "approved", lifecycle: "current",
    confirmed_at: now, evidence_hash: "decision-hash", reason: "已核对固定证据。",
    evidence: { portfolio_id: "portfolio", account_id: "account" },
  } as DecisionRead;
  const evidence = {
    contract: "wealth-os.decision-outcome-evidence/v1" as const,
    portfolio_id: "portfolio", account_id: "account",
    decision, decision_evidence_hash: decision.evidence_hash,
    decision_valuation_id: "valuation", decision_valuation_hash: "valuation-hash",
    decision_risk_id: "risk", trades: [],
  };
  const saved = {
    id: "other-review", decision_id: decision.id, status: "not_executed",
    recorded_at: now, recorded_by: "alice", assessment: "另一会话已登记。",
    review: "等待确认回执。", difference: null, replaces_id: null,
    actions: [], reversed_posting_ids: [], evidence, evidence_hash: "preview-hash",
  } satisfies OutcomeRead;
  vi.mocked(fetchActualPortfolios).mockResolvedValue([{ id: "portfolio", name: "组合" }] as Awaited<ReturnType<typeof fetchActualPortfolios>>);
  vi.mocked(fetchActualAccounts).mockResolvedValue([{ id: "account", portfolio_id: "portfolio", name: "账户" }] as Awaited<ReturnType<typeof fetchActualAccounts>>);
  vi.mocked(fetchDecisions).mockResolvedValue({ items: [decision] });
  vi.mocked(fetchDecision).mockResolvedValue(decision);
  vi.mocked(fetchOutcomes).mockResolvedValueOnce({ items: [] }).mockResolvedValue({ items: [saved] });
  vi.mocked(fetchOutcome).mockResolvedValue(saved);
  vi.mocked(previewOutcome).mockResolvedValue({ evidence, evidence_hash: saved.evidence_hash });
  vi.mocked(recordOutcome).mockResolvedValue({ ...saved, id: "saved", replaces_id: saved.id });

  const client = new QueryClient();
  render(<QueryClientProvider client={client}>
    <DecisionOutcomesWorkspace initial={{ portfolio: "portfolio", account: "account", decision: decision.id }} />
  </QueryClientProvider>);
  const action = (name: string) => screen.getByRole("button", { name });
  fireEvent.click(await screen.findByRole("button", { name: "开始核验" }));
  fireEvent.pointerDown(screen.getByRole("combobox", { name: "人工核验结果" }), {
    button: 0, ctrlKey: false, pointerId: 1, pointerType: "mouse",
  });
  fireEvent.click(await screen.findByRole("option", { name: "未执行" }));
  fireEvent.click(action("预览核验证据"));
  fireEvent.change(await screen.findByLabelText("核验依据"), { target: { value: "核对账单。" } });
  fireEvent.change(screen.getByLabelText("复盘结论"), { target: { value: "保留人工草稿。" } });

  act(() => {
    client.setQueryData(["decision-outcomes", "alice:trader", "account", decision.id, ""], { items: [saved] });
  });
  await screen.findByText("已保存的复核版本已更新");
  expect(screen.getByLabelText<HTMLTextAreaElement>("复盘结论").value).toBe("保留人工草稿。");
  expect(action("保存人工复盘").hasAttribute("disabled")).toBe(true);
  fireEvent.click(action("以新版为基础继续"));
  expect(screen.queryByRole("button", { name: "保存人工复盘" })).toBeNull();

  fireEvent.click(action("预览核验证据"));
  expect((await screen.findByLabelText<HTMLTextAreaElement>("复盘结论")).value).toBe("保留人工草稿。");
  fireEvent.click(action("保存人工复盘"));
  await waitFor(() => expect(recordOutcome).toHaveBeenCalledWith("sample", expect.objectContaining({
    replaces_id: saved.id, review: "保留人工草稿。", evidence_hash: saved.evidence_hash,
  }), expect.any(String)));
});
