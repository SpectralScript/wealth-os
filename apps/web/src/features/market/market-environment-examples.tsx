"use client";

import { useQuery } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketEnvironmentRuleNames } from "./market-environment-state";
import { marketStrategyNames, readMarketEnvironmentExamples } from "./market-monitor-client";

type Example = OpenApiSchemas["MarketEnvironmentExampleRead"];
type Metric = OpenApiSchemas["MarketExampleMetricRead"];

const copy = {
  defensive_divergence: {
    option: "指数上涨，科技走弱",
    title: "指数上涨，但科技股普遍下跌",
    reading: "沪深300上涨，等权指数回落，B20仅为32%。市场内部走弱，银行走强提示可能存在防御性结构行情。电子板块仍弱，判断科技反弹需要独立证据。",
    focus: "观察银行板块能否成为持续主线",
    verification: ["核对银行成分股广度、行业斜率和强势持续率", "结合行业成交额占比与市场风险", "单独核验科技股广度是否修复"],
  },
  technology_rebound: {
    option: "科技下跌后反弹",
    title: "科技股长期下跌后出现明显反弹",
    reading: "Slope60仍为负，Slope5已为正，B20从25%升至48%，电子板块近期走强。这组证据支持研究阶段性反弹。广度变化按五个交易日口径演示。",
    focus: "",
    verification: ["补齐AR5和新低股票占比，核验修复范围", "核验板块内部广度、近三日量价承接与斜率转折", "检查市场风险和隔夜跳空风险"],
  },
  communication_leadership: {
    option: "横盘中的通信主线",
    title: "大盘横盘，但通信板块持续走强",
    reading: "等权指数近20日仅涨0.8%，通信板块同期上涨22%，且内部B20和排名持续率较高，支持研究局部结构性主线。",
    focus: "",
    verification: ["补齐通信板块Slope20和成交额占比变化", "复核行业拥挤程度及市场风险", "验证产业或事件催化能否持续支持主线"],
  },
} satisfies Record<Example["id"], { option: string; title: string; reading: string; focus: string; verification: string[] }>;

const marketNames: Record<Example["market"], string> = {
  M0: "未知或混合", M1: "普涨牛市", M2: "结构性牛市", M3: "震荡市场", M4: "下跌后的反弹", M5: "持续下跌",
};
const labels: Record<string, { text: string; format: "return" | "slope" | "ratio" | "multiple" }> = {
  csi300_return20: { text: "沪深300近20日", format: "return" },
  equal_return20: { text: "全市场等权近20日", format: "return" },
  breadth20: { text: "市场B20", format: "ratio" },
  bank_return20: { text: "银行板块近20日", format: "return" },
  electronics_return20: { text: "电子板块近20日", format: "return" },
  premium: { text: "昨日涨停溢价", format: "return" },
  prior_drawdown: { text: "全市场前期回撤", format: "ratio" },
  slope60: { text: "Slope60", format: "slope" },
  slope5: { text: "Slope5", format: "slope" },
  breadth_repair: { text: "市场B20变化", format: "ratio" },
  vr20: { text: "市场成交额比率", format: "multiple" },
  electronics_return5: { text: "电子板块近5日", format: "return" },
  communication_return20: { text: "通信板块近20日", format: "return" },
  communication_breadth20: { text: "通信板块内部B20", format: "ratio" },
  communication_persistence: { text: "通信板块强势持续率", format: "ratio" },
};
const industryRules: Record<string, string> = {
  positive_return: "近20日绝对收益为正", relative_return: "较等权超额至少5个百分点",
  positive_slope: "板块Slope20为正", industry_breadth: "成分B20至少65%",
  industry_persistence: "近10日进入行业前五至少6次", amount_share: "成交额占比稳定或提升",
};
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 0 });
const signed = new Intl.NumberFormat("zh-CN", {
  style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1, signDisplay: "exceptZero",
});
const slope = new Intl.NumberFormat("zh-CN", {
  style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
});
const points = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1, signDisplay: "exceptZero" });
const multiple = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function MarketEnvironmentExamples() {
  const { accessToken, user } = useSession();
  const query = useQuery({
    queryKey: ["market-environment-examples", user?.id],
    queryFn: ({ signal }) => readMarketEnvironmentExamples(accessToken!, signal),
    enabled: !!accessToken, retry: false, staleTime: 300_000,
  });
  if (query.isPending) {
    return <div role="status"><LoadingState>正在读取市场实例…</LoadingState></div>;
  }
  if (!query.data?.length) {
    return <EmptyState title="暂时无法读取市场实例"
      action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />;
  }
  return <Tabs defaultValue={query.data[0].id} className="min-w-0">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <TabsList aria-label="市场实例" className="h-auto flex-wrap justify-start">
        {query.data.map((example) => <TabsTrigger value={example.id} key={example.id}>{copy[example.id].option}</TabsTrigger>)}
      </TabsList>
      <span className="text-xs text-muted-foreground">假设数据</span>
    </div>
    {query.data.map((example) => <TabsContent value={example.id} key={example.id}>
      <ExampleContent example={example} />
    </TabsContent>)}
  </Tabs>;
}

function ExampleContent({ example }: { example: Example }) {
  const content = copy[example.id];
  const focus = example.focus.length
    ? example.focus.map((strategy) => `${strategy} ${marketStrategyNames[strategy]}`).join("、")
    : content.focus;
  return <div className="grid min-w-0 gap-4 pt-2">
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-2">
      <h3 className="text-lg font-semibold">{content.title}</h3>
      {example.hypothesis ? <Badge variant="secondary">{example.hypothesis} 候选特征</Badge> : null}
      <span className="text-xs text-muted-foreground">模型判定 · {example.market} {marketNames[example.market]}</span>
    </div>
    <Card className="shadow-none">
      <CardContent className="px-4 py-3">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3">
          {example.metrics.map((metric) => <div key={metric.code} className="min-w-0">
            <dt className="text-xs text-muted-foreground">{labels[metric.code]?.text ?? metric.code}</dt>
            <dd className="mt-1 text-lg font-semibold tabular-nums">{metricValue(metric)}</dd>
          </div>)}
        </dl>
      </CardContent>
    </Card>
    <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="grid content-start gap-2 text-sm">
        <p className="leading-relaxed text-muted-foreground">{content.reading}</p>
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <span className="text-muted-foreground">研究方向</span>
          <strong className="font-medium">{focus}</strong>
        </div>
        {example.opportunities.priorities.length ? <p className="text-xs text-muted-foreground">
          可用研究路由 · {example.opportunities.priorities.join("、")}
        </p> : <p className="text-xs text-muted-foreground">
          研究路由待确认{example.risk === "unknown" ? " · 风险证据未提供" : ""}
        </p>}
      </div>
      <Card className="shadow-none">
        <CardHeader className="px-4 py-3">
          <CardTitle asChild className="text-sm"><h4>还需核查</h4></CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-3 pt-0">
          <ul className="grid list-disc gap-1.5 pl-4 text-sm text-muted-foreground">
            {content.verification.map((text) => <li key={text}>{text}</li>)}
          </ul>
        </CardContent>
      </Card>
    </div>
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">对照 {example.rule_market} 量化规则</summary>
      <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        <Checks title={marketNames[example.rule_market]} checks={example.checks} names={marketEnvironmentRuleNames} />
        {example.industries.map((industry) =>
          <Checks key={industry.name} title={industry.name} checks={industry.checks} names={industryRules}
            relative={industry.relative20} />)}
      </div>
    </details>
  </div>;
}

function metricValue(metric: Metric) {
  if (metric.value == null) return "—";
  const format = labels[metric.code]?.format;
  if (metric.previous != null) return `${percent.format(metric.previous)} → ${percent.format(metric.value)}`;
  if (format === "multiple") return `${multiple.format(metric.value)} 倍`;
  if (format === "slope") return `${slope.format(metric.value)}/日`;
  return format === "return" ? signed.format(metric.value) : percent.format(metric.value);
}

function Checks({ title, checks, names, relative }: {
  title: string; checks: Record<string, boolean | null>; names: Record<string, string>; relative?: number | null;
}) {
  return <Card className="shadow-none">
    <CardHeader className="px-4 py-3">
      <CardTitle asChild className="text-sm"><h4>{title}</h4></CardTitle>
      {relative != null ? <p className="text-xs text-muted-foreground">较全市场等权超额 {points.format(relative * 100)} 个百分点</p> : null}
    </CardHeader>
    <CardContent className="px-4 pb-3 pt-0">
      <dl className="grid gap-2">
        {Object.entries(checks).map(([key, passed]) => <div key={key} className="flex justify-between gap-2 text-xs">
          <dt className="text-muted-foreground">{names[key] ?? key}</dt>
          <dd className="shrink-0 font-medium">{passed == null ? "待核验" : passed ? "满足" : "未达标"}</dd>
        </div>)}
      </dl>
    </CardContent>
  </Card>;
}
