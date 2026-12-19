"use client";

import { CardGrid } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import dynamic from "next/dynamic";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import type { BreadthChartLine } from "./market-breadth-chart";
import { mechanismNames, type MarketMechanism } from "./market-mechanisms";

const MechanismChart = dynamic(() => import("./market-breadth-chart").then(module => module.MarketBreadthChart), {
  ssr: false,
  loading: () => <div className="h-48"><LoadingState>正在加载示意图…</LoadingState></div>,
});
const steps = Array.from({ length: 12 }, (_, i) => `T${i}`);
const mechanismIds = Object.keys(mechanismNames) as MarketMechanism[];
const valueRange = [-12, 12] as const;
const emptyBenchmark = { name: "", values: [] };
const noDateSelection = () => {};

const scenarios: Record<MarketMechanism, {
  path: string;
  fit: string;
  failure: string;
  lines: BreadthChartLine[];
}> = {
  trend: {
    path: "回调后的低点和反弹后的高点依次抬升。",
    fit: "动量、突破、主升浪",
    failure: "突破后缺少延续，高低点结构走弱，市场广度收缩。",
    lines: [{ name: "市场", color: "--primary", unit: "%", values: [0, 1, 0.6, 2.2, 3.8, 2.9, 5, 6.8, 5.9, 8, 8.4, 10.2] }],
  },
  reversion: {
    path: "价格反复穿越区间中部，短暂突破上沿后又回到区间。",
    fit: "区间波段、反弹",
    failure: "价格持续远离区间，均值和波动范围发生变化。",
    lines: [
      { name: "市场", color: "--primary", unit: "%", values: [0, 1.2, 3.5, 1.1, -1.5, -3.1, -0.5, 1.8, 4.5, 1.9, -1.2, 0.4] },
      { name: "区间上沿", color: "--muted-foreground", unit: "%", values: Array<number>(steps.length).fill(4) },
      { name: "区间下沿", color: "--muted-foreground", unit: "%", values: Array<number>(steps.length).fill(-4) },
    ],
  },
  structural: {
    path: "宽基近似横盘，同期强势行业逐步跑赢。",
    fit: "主线龙头、行业轮动",
    failure: "行业相对强度或内部广度下降，领涨家数减少。",
    lines: [
      { name: "宽基", color: "--muted-foreground", unit: "%", values: [0, -0.5, 0.2, 0.3, -0.7, -0.9, 0.2, 0.6, 0.2, -0.5, 0.5, 0.4] },
      { name: "强势行业", color: "--primary", unit: "%", values: [0, 0.8, 1.2, 2.9, 3.4, 2.3, 4.8, 5.9, 5.2, 7.9, 8.8, 10.4] },
    ],
  },
  risk: {
    path: "价格持续下行，短暂反弹后再次跌到更低位置。",
    fit: "空仓观察、复核退出与风险条件",
    failure: "在反弹未经广度和趋势确认时追随短线修复，容易遇到下行延续。",
    lines: [{ name: "市场", color: "--primary", unit: "%", values: [0, -1.8, -2.5, -1.1, -4.2, -5.4, -3.8, -6.7, -8.4, -7.7, -9.5, -11] }],
  },
};

export function MarketEnvironmentPrinciples() {
  return <ContentLayout layout="grid" spacing="compact">
    <p className="text-sm text-muted-foreground">市场环境是一段时间内相对稳定的交易行为与价格统计特征。</p>
    <CardGrid aria-label="市场环境的三个层次" layout="triple">
      <Card variant="flat">
        <CardHeading size="small" title="市场驱动力" />
        <CardContent className="grid gap-2 px-3 pb-3 pt-0 text-sm text-muted-foreground">
          <p>经济周期、货币政策、产业变化、企业盈利和重大事件可作为解读背景，具体归因需要独立证据。</p>
          <Button asChild variant="outline" size="sm" className="w-fit h-auto min-h-9 max-w-full whitespace-normal"><Link href="/research/events" prefetch={false}>查看事件研究</Link></Button>
        </CardContent>
      </Card>
      <Card variant="flat">
        <CardHeading size="small" title="参与者行为" />
        <CardContent className="px-3 pb-3 pt-0 text-sm text-muted-foreground">
          <p>资金配置、风险偏好、跟随交易和获利兑现可形成可检验的行为假设，需结合订单或其他可追溯证据验证。</p>
        </CardContent>
      </Card>
      <Card variant="flat">
        <CardHeader className="px-3 py-2">
          <CardTitle asChild className="text-sm"><h3>可观测市场特征</h3></CardTitle>
          <Badge variant="secondary" className="w-fit">分类与回测的输入</Badge>
        </CardHeader>
        <CardContent className="grid gap-2 px-3 pb-3 pt-0 text-sm text-muted-foreground">
          <p>用价格趋势、广度、成交额、板块强弱、波动率、涨跌停与赚钱效应识别市场状态，再由已确认状态和风险约束研究路由。</p>
          <Button asChild variant="outline" size="sm" className="w-fit h-auto min-h-9 max-w-full whitespace-normal"><Link href="/market/overview#market-state-title" prefetch={false}>核对收盘证据</Link></Button>
        </CardContent>
      </Card>
    </CardGrid>

    <Card variant="flat" className="min-w-0">
      <Tabs defaultValue="trend" activationMode="manual">
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 px-3 py-2">
          <InlineGroup>
            <CardTitle asChild className="text-sm"><h3>价格机制与策略适用条件</h3></CardTitle>
            <Badge variant="outline">模拟走势</Badge>
          </InlineGroup>
          <TabsList aria-label="价格机制示意">
            {mechanismIds.map(id => <TabsTrigger key={id} value={id}>{mechanismNames[id]}</TabsTrigger>)}
          </TabsList>
        </CardHeader>
        <CardContent className="min-w-0 px-3 pb-3 pt-0">
          {mechanismIds.map(id => {
            const scenario = scenarios[id];
            return <TabsContent key={id} value={id} className="mt-0 min-w-0">
              <div className="grid min-w-0 gap-x-5 gap-y-3 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
                <figure className="min-w-0">
                  <MechanismChart dates={steps} benchmark={emptyBenchmark} lines={scenario.lines}
                    fixedRatio={false} separateChange={false} onDate={noDateSelection}
                    axisName="相对起点变化" valueRange={valueRange}
                    ariaLabel={`${mechanismNames[id]}模拟走势`} fallbackDescription={null} />
                  <figcaption className="px-2 text-xs text-muted-foreground">{scenario.path} 数值为合成示例。</figcaption>
                </figure>
                <dl className="grid content-start gap-3 py-2 text-sm">
                  <div><dt className="text-xs text-muted-foreground">适配研究</dt><dd className="mt-1 font-medium">{scenario.fit}</dd></div>
                  <div><dt className="text-xs text-muted-foreground">失效复核</dt><dd className="mt-1">{scenario.failure}</dd></div>
                </dl>
              </div>
            </TabsContent>;
          })}
        </CardContent>
      </Tabs>
    </Card>
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
      <p>按环境对照净收益、回撤与成交成本，检验过滤规则能否减少策略的低胜算阶段。</p>
      <Button asChild variant="outline" size="sm"><Link href="/market/validation" prefetch={false}>样本外验证</Link></Button>
    </div>
  </ContentLayout>;
}
