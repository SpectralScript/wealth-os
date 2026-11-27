import Link from "next/link";

import { Button } from "@/components/ui/button";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { mechanismByMarket, mechanismNames } from "./market-mechanisms";
import { formatMarketNumber, formatMarketPercent } from "./market-monitor-client";

type Snapshot = OpenApiSchemas["MarketEnvironmentRead"];
type State = OpenApiSchemas["MarketEnvironmentStateRead"];
type Evidence = State["evidence"];

const slope = (value: number | null) => value === null ? "—" : `${formatMarketPercent(value)}/日`;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const fraction = (value?: number | null) => value == null ? "—" : percent.format(value);
const points = (value: number | null) => value === null ? "—" : `${formatMarketNumber(value * 100, true)} 个百分点`;

const observations: Record<Exclude<State["market"], "M0">, {
  interpretation: string;
  review: string;
  facts: (evidence: Evidence) => [string, string][];
}> = {
  M1: {
    interpretation: "多个周期同向且有较多股票参与时，可以核验上涨是否持续。",
    review: "复核中期斜率与市场广度是否同步走弱。",
    facts: e => [["Slope20", slope(e.slope20)], ["Slope60", slope(e.slope60)], ["B20", fraction(e.breadth20)]],
  },
  M2: {
    interpretation: "主线行业的相对收益、成分股参与度与持续性，决定局部强势是否值得继续研究。",
    review: "复核行业内部广度、持续率与相对强度是否一起转弱。",
    facts: e => {
      const leader = e.leaders[0];
      return [
        ["主线及近 20 日较等权超额", leader ? leader.name + " · " + points(leader.relative20) : "—"],
        ["行业 B20", fraction(leader?.above_ma20)],
        ["10 日强势持续率", fraction(leader?.top5_persistence)],
      ];
    },
  },
  M3: {
    interpretation: "横向波动中可检验价格是否反复回到区间，单次突破需要后续延续证据。",
    review: "复核区间边界是否被持续突破，以及波动风险是否上升。",
    facts: e => [
      ["Slope20", slope(e.slope20)],
      ["R²20", formatMarketNumber(e.r2_20)],
      ["ER20", formatMarketNumber(e.er20)],
    ],
  },
  M4: {
    interpretation: "阶段性修复可从短周期斜率和广度变化交叉核验，再跟踪反弹能否扩散。",
    review: "复核广度修复是否逆转，或指数是否再创新低。",
    facts: e => [["Slope5", slope(e.slope5)], ["B20", fraction(e.breadth20)], ["B20 近 5 日变化", points(e.breadth_change5)]],
  },
  M5: {
    interpretation: "持续走弱时先观察跌势是否扩散，再核验退出条件与反弹持续性。",
    review: "复核广度是否持续改善、短期斜率是否转正。",
    facts: e => [["Slope20", slope(e.slope20)], ["B20", fraction(e.breadth20)], ["B60", fraction(e.breadth60)]],
  },
};

export function MarketMechanismContext({ data }: { data: Snapshot }) {
  const { state, status, trade_date } = data;
  if (!state || !trade_date || (status !== "ok" && status !== "incomplete")
    || state.market === "M0" || state.reason !== "confirmed" || state.core_factors?.quality_passed === false
    || state.transition?.reason === "confirming" || state.transition?.reason === "missing") return null;

  const observation = observations[state.market];
  const mechanism = state.market === "M4" ? "阶段性修复" : state.market === "M3" ? "均值回归假设"
    : mechanismNames[mechanismByMarket[state.market]];
  const vetoed = state.risk === "veto" || state.transition?.risk_override || state.route.mode === "blocked";
  const permitted = state.route.mode === "research" && (state.risk === "normal" || state.risk === "low")
    && state.route.allowed.length > 0;
  const researchStatus = vetoed ? "风险否决，保持观察" : permitted ? "以当前收盘路由开放的研究方向为准" : "当前保持观察";

  return <details className="text-sm">
    <summary className="cursor-pointer text-muted-foreground">当前环境解读 · {mechanism}</summary>
    <div className="mt-2 grid gap-2">
      <p>{observation.interpretation}</p>
      <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-3">
        {observation.facts(state.evidence).map(([label, value]) => <div key={label}>
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="font-medium tabular-nums">{value}</dd>
        </div>)}
      </dl>
      <p className="text-muted-foreground">{observation.review}</p>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-medium">{researchStatus}</span>
        <Button asChild variant="link" size="sm" className="h-auto p-0">
          <Link href="/market/validation" prefetch={false}>查看样本外验证</Link>
        </Button>
      </div>
    </div>
  </details>;
}
