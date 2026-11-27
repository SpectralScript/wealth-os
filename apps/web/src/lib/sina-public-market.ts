import type { PublicMarketItem, PublicMarketOverview } from "@/types/public-market";
import { nowChinaIsoString } from "@/lib/time";

type PublicMarketTarget = {
  symbol: string;
  name: string;
  market: string;
  parser: "cn-index" | "hk-index" | "us-index" | "fx";
  trendSymbol?: string;
};

type PublicMarketBuilder = {
  fetchQuoteText: () => Promise<string>;
  fetchTrendPoints: (symbol: string) => Promise<number[]>;
};

const SINA_FRESH_MS = 30_000;
const SINA_FAILURE_MS = 5_000;
let quoteCache: { expiresAt: number; promise: Promise<PublicMarketOverview> } | undefined;

const SINA_SOURCE = "新浪财经公开行情";
const SINA_QUOTE_URL = "https://hq.sinajs.cn/list=";
const SINA_TREND_URL =
  "https://quotes.sina.cn/cn/api/openapi.php/CN_MinlineService.getMinlineData?symbol=";

const publicMarketTargets: PublicMarketTarget[] = [
  {
    symbol: "sh000300",
    name: "沪深 300",
    market: "A 股宽基",
    parser: "cn-index",
    trendSymbol: "sh000300",
  },
  {
    symbol: "sh000905",
    name: "中证 500",
    market: "A 股中盘",
    parser: "cn-index",
    trendSymbol: "sh000905",
  },
  {
    symbol: "hkHSTECH",
    name: "恒生科技",
    market: "港股科技",
    parser: "hk-index",
  },
  {
    symbol: "gb_ndx",
    name: "纳斯达克 100",
    market: "美股科技",
    parser: "us-index",
  },
  {
    symbol: "int_sp500",
    name: "标普 500",
    market: "美股宽基",
    parser: "us-index",
  },
  {
    symbol: "fx_susdcnh",
    name: "美元/离岸人民币",
    market: "汇率",
    parser: "fx",
  },
];

function toNumber(value: string | undefined) {
  if (!value || value === "--") {
    return null;
  }

  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function round(value: number | null, digits = 2) {
  if (value === null) {
    return null;
  }

  return Number(value.toFixed(digits));
}

function normalizeDateTime(date: string | undefined, time?: string) {
  if (!date) {
    return null;
  }

  const normalizedDate = date.replaceAll("/", "-");
  const normalizedTime = time?.trim() || "00:00:00";
  return `${normalizedDate}T${normalizedTime.length === 5 ? `${normalizedTime}:00` : normalizedTime}+08:00`;
}

function parseSinaVariables(text: string) {
  const rows = new Map<string, string[]>();
  const pattern = /var hq_str_([a-zA-Z0-9_]+)="([^"]*)";/g;
  let match = pattern.exec(text);

  while (match) {
    rows.set(
      match[1],
      match[2].split(",").map((value) => value.trim()),
    );
    match = pattern.exec(text);
  }

  return rows;
}

function parseQuote(target: PublicMarketTarget, fields: string[]): Omit<PublicMarketItem, "points"> | null {
  if (target.parser === "cn-index") {
    const previousClose = toNumber(fields[2]);
    const price = toNumber(fields[3]);
    const change = price !== null && previousClose !== null ? price - previousClose : null;
    const changePercent =
      change !== null && previousClose !== null && previousClose !== 0 ? (change / previousClose) * 100 : null;

    return {
      symbol: target.symbol,
      name: target.name,
      market: target.market,
      price: round(price),
      change: round(change),
      change_percent: round(changePercent),
      updated_at: normalizeDateTime(fields[30], fields[31]),
    };
  }

  if (target.parser === "hk-index") {
    return {
      symbol: target.symbol,
      name: target.name,
      market: target.market,
      price: round(toNumber(fields[5])),
      change: round(toNumber(fields[7])),
      change_percent: round(toNumber(fields[8])),
      updated_at: normalizeDateTime(fields[17], fields[18]),
    };
  }

  if (target.parser === "us-index") {
    const isGlobalIndex = target.symbol.startsWith("int_");
    return {
      symbol: target.symbol,
      name: target.name,
      market: target.market,
      price: round(toNumber(fields[1])),
      change: round(toNumber(isGlobalIndex ? fields[2] : fields[4])),
      change_percent: round(toNumber(isGlobalIndex ? fields[3] : fields[2])),
      updated_at: isGlobalIndex ? nowChinaIsoString() : normalizeDateTime(fields[3]?.slice(0, 10), fields[3]?.slice(11)),
    };
  }

  const price = toNumber(fields[1]);
  const change = toNumber(fields[11]);
  const changePercent = toNumber(fields[10]);

  return {
    symbol: target.symbol,
    name: target.name,
    market: target.market,
    price: round(price, 4),
    change: round(change, 4),
    change_percent: round(changePercent),
    updated_at: normalizeDateTime(fields[17], fields[0]),
  };
}

function fallbackPoints(item: Omit<PublicMarketItem, "points">) {
  if (item.price === null || item.change === null) {
    return [];
  }

  return [round(item.price - item.change, 4), item.price].filter((point): point is number => point !== null);
}

export async function buildPublicMarketOverview({
  fetchQuoteText,
  fetchTrendPoints,
}: PublicMarketBuilder): Promise<PublicMarketOverview> {
  const rows = parseSinaVariables(await fetchQuoteText());
  const items = await Promise.all(
    publicMarketTargets.map(async (target) => {
      const quote = rows.get(target.symbol);
      if (!quote) {
        return null;
      }

      const item = parseQuote(target, quote);
      if (!item || item.price === null) {
        return null;
      }

      const trendPoints = target.trendSymbol ? await fetchTrendPoints(target.trendSymbol).catch(() => []) : [];
      return {
        ...item,
        points: trendPoints.length >= 2 ? trendPoints : fallbackPoints(item),
      };
    }),
  );

  const availableItems = items.filter((item): item is PublicMarketItem => item !== null);
  if (availableItems.length === 0) {
    throw new Error("未能获取公开市场行情。");
  }

  return {
    source: SINA_SOURCE,
    updated_at: nowChinaIsoString(),
    items: availableItems,
  };
}

async function fetchSinaText(url: string) {
  const response = await fetch(url, {
    headers: {
      Referer: "https://finance.sina.com.cn",
      "User-Agent": "Mozilla/5.0",
    },
    cache: "no-store",
    signal: AbortSignal.timeout(7_000),
  });

  if (!response.ok) {
    throw new Error(`新浪公开行情请求失败，状态码 ${response.status}`);
  }

  const buffer = await response.arrayBuffer();
  try {
    return new TextDecoder("gb18030").decode(buffer);
  } catch {
    return new TextDecoder("utf-8").decode(buffer);
  }
}

async function fetchSinaTrendPoints(symbol: string) {
  const text = await fetchSinaText(`${SINA_TREND_URL}${encodeURIComponent(symbol)}`);
  const payload = JSON.parse(text) as {
    result?: {
      data?: Array<{ p?: string }>;
    };
  };

  return (
    payload.result?.data
      ?.map((point) => toNumber(point.p))
      .filter((point): point is number => point !== null)
      .slice(-60) ?? []
  );
}

export function fetchSinaPublicMarketOverview() {
  if (quoteCache && quoteCache.expiresAt > Date.now()) {
    return quoteCache.promise;
  }
  const symbols = publicMarketTargets.map((target) => target.symbol).join(",");

  const entry = {
    expiresAt: Infinity,
    promise: buildPublicMarketOverview({
      fetchQuoteText: () => fetchSinaText(`${SINA_QUOTE_URL}${symbols}`),
      fetchTrendPoints: fetchSinaTrendPoints,
    }),
  };
  quoteCache = entry;
  void entry.promise.then(
    () => { entry.expiresAt = Date.now() + SINA_FRESH_MS; },
    () => { entry.expiresAt = Date.now() + SINA_FAILURE_MS; },
  );
  return entry.promise;
}
