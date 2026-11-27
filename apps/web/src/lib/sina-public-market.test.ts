import { describe, expect, it, vi } from "vitest";

import { buildPublicMarketOverview } from "./sina-public-market";

describe("新浪公开行情解析", () => {
  it("从指数、港股和汇率行情文本生成公开市场概览", async () => {
    const overview = await buildPublicMarketOverview({
      fetchQuoteText: async () =>
        [
          'var hq_str_sh000300="沪深300,4911.6223,4914.5971,4859.5927,4935.6173,4832.6899,0,0,276967769,887687426985,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,2026-05-15,16:15:00,00,";',
          'var hq_str_hkHSTECH="HSTECH,恒生科技指数,5069.460,5076.200,5069.460,4910.760,4941.140,-135.060,-2.661,0.00000,0.00000,74128005,2031431951,0.000,0.000,6715.460,4619.670,2026/05/15,16:09";',
          'var hq_str_fx_susdcnh="05:00:05,6.811100,6.815200,6.812600,12,6.812300,6.812300,6.811100,6.811100,离岸人民币（香港）,-0.020000,-0.001500,0.0001762,,6.995700,6.781700,,2026-05-16";',
        ].join("\n"),
      fetchTrendPoints: async (symbol) =>
        symbol === "sh000300" ? [4911.62, 4912.89, 4908.79, 4859.59] : [],
    });

    expect(overview.source).toBe("新浪财经公开行情");
    expect(overview.items).toHaveLength(3);
    expect(overview.items[0]).toMatchObject({
      symbol: "sh000300",
      name: "沪深 300",
      price: 4859.59,
      change_percent: -1.12,
      points: [4911.62, 4912.89, 4908.79, 4859.59],
    });
    expect(overview.items[1]).toMatchObject({
      symbol: "hkHSTECH",
      name: "恒生科技",
      price: 4910.76,
      change_percent: -2.66,
    });
    expect(overview.items[2]).toMatchObject({
      symbol: "fx_susdcnh",
      name: "美元/离岸人民币",
      price: 6.8111,
      change_percent: -0.02,
    });
  });
});

it("合并公开行情并发请求，在有效期内复用并在过期后重新读取", async () => {
  vi.resetModules();
  const { fetchSinaPublicMarketOverview } = await import("./sina-public-market");
  const clock = vi.spyOn(Date, "now").mockReturnValue(100_000);
  const upstream = vi.fn(async (url: string) => new Response(url.includes("hq.sinajs.cn")
    ? 'var hq_str_sh000300="CSI300,4911.6223,4914.5971,4859.5927,4935.6173,4832.6899,0,0,276967769,887687426985,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,2026-05-15,16:15:00,00,";'
    : '{"result":{"data":[{"p":"4911.62"},{"p":"4859.59"}]}}'));
  vi.stubGlobal("fetch", upstream);

  try {
    const first = fetchSinaPublicMarketOverview();
    expect(fetchSinaPublicMarketOverview()).toBe(first);
    await first;
    await fetchSinaPublicMarketOverview();
    expect(upstream).toHaveBeenCalledTimes(2);

    clock.mockReturnValue(130_001);
    await fetchSinaPublicMarketOverview();
    expect(upstream).toHaveBeenCalledTimes(4);
  } finally {
    vi.unstubAllGlobals();
    clock.mockRestore();
  }
});
