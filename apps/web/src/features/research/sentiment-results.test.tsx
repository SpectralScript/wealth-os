import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import type { SentimentReplayRead } from "@/lib/api/research-judgments";

import { SentimentReplayTables } from "./sentiment-results";

it("限价队列的保守容量独立展示，纸面成交仍未核实", () => {
  const outcomes = [{
    symbol: "600000.SH", variant: "full", event_id: null, exit_reason: null,
    executions: [{
      horizon: 1, status: "queue_unverified", remaining: 0, fees: "0", overnight: null,
      net_return: null, request_hash: null, exit: null, entry: {
        side: "buy", at: "2026-09-01T09:31:00+08:00", requested: 1000, price: "11", visible: 0,
        possible_after_queue: 200, ahead: 1000, traded: 1200, cancellations: 200, filled: 0,
        execution_price: null, status: "queue_unverified", reason: "limit_queue_model",
        quote_source: "合成盘口", queue_source: "合成队列", queue_through: "2026-09-01T09:33:00+08:00",
      },
    }],
  }] satisfies SentimentReplayRead["outcomes"];
  const result = { outcomes, comparisons: [] };
  render(<SentimentReplayTables result={result} horizon={1} variant="full" />);
  const orders = within(screen.getByRole("table", { name: "定时纸面订单" }));
  expect(orders.getByText(/保守容量 200 股/)).toBeTruthy();
  expect(orders.getByText("0 / 1000 股 · 排队成交未核实")).toBeTruthy();
  expect(orders.getByText(/合成队列/)).toBeTruthy();
});
