export type Observation = {
  day: string;
  equity: number;
  drawdown?: number;
  basis?: { net_flow?: number; cash?: number; debt?: number };
};

export function performanceRows(days: Observation[], capital: number, openingFlow?: number) {
  let previous: number | null = 0;
  let priorFlow: number | null = 0;
  let priorEquity = capital;
  let netValue: number | null = capital > 0 ? 1 : null;
  let peak = 1;
  return days.map(({ day, equity, basis, drawdown }) => {
    const flow =
      Number.isFinite(capital) && openingFlow != null && basis?.net_flow != null
        ? basis.net_flow - openingFlow
        : null;
    const periodFlow: number | null = flow == null || priorFlow == null ? null : flow - priorFlow;
    priorFlow = flow;
    const profit = flow == null ? null : Number((equity - capital - flow).toFixed(4));
    const change: number | null = profit == null || previous == null ? null : profit - previous;
    previous = profit;
    // 按期末出入金近似，净值只链接有完整资金依据的相邻收盘。
    if (change == null || netValue == null) netValue = null;
    else if (priorEquity > 0) netValue *= 1 + change / priorEquity;
    else if (priorEquity === 0 && periodFlow != null && periodFlow > 0) netValue *= equity / periodFlow;
    else if (priorEquity !== 0 || change !== 0) netValue = null;
    priorEquity = equity;
    if (netValue != null) peak = Math.max(peak, netValue);
    return {
      day,
      equity,
      profit,
      change,
      flow,
      periodFlow,
      cash: basis?.cash ?? null,
      debt: basis?.debt ?? null,
      nav: netValue,
      drawdown: drawdown != null ? -Math.abs(drawdown) : netValue != null ? netValue / peak - 1 : null,
    };
  });
}
