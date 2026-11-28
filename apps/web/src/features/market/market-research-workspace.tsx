"use client";

import { ArrowLeft } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Tabs, TabsContent } from "@/components/ui/tabs";

import { MarketCloseExample } from "./market-daily-dashboard";
import { MarketEnvironmentExamples } from "./market-environment-examples";
import { MarketOpportunitySimulator } from "./market-opportunity-simulator";
import { MarketWorkspaceTabs, useMarketWorkspaceView } from "./market-workspace-layout";

const Validation = dynamic(() => import("./market-validation-workspace").then((module) => module.MarketValidationWorkspace), {
  loading: () => <LoadingState>正在打开样本外验证…</LoadingState>,
});
const Principles = dynamic(() => import("./market-environment-principles").then((module) => module.MarketEnvironmentPrinciples), {
  loading: () => <LoadingState>正在打开识别原理…</LoadingState>,
});

const views = [
  { value: "validation", label: "样本外验证" },
  { value: "simulation", label: "路由模拟" },
  { value: "examples", label: "典型实例" },
  { value: "principles", label: "识别原理" },
] as const;
const aliases = { "market-validation-form": "validation" };

export function MarketResearchWorkspace() {
  const view = useMarketWorkspaceView(views, aliases);
  const [visitedValidation, setVisitedValidation] = useState(false);
  const [showCloseExample, setShowCloseExample] = useState(false);
  return <PageStack className="gap-4">
    <PageHeader title="行情研究验证" actions={
      <Button asChild size="sm" variant="outline"><Link href="/market/overview#market-opportunity-title">
        <ArrowLeft aria-hidden="true" />收盘策略评估
      </Link></Button>
    } />
    <Tabs value={view.value} onValueChange={(value) => {
      if (view.value === "validation") setVisitedValidation(true);
      view.setValue(value);
    }} activationMode="manual" className="min-w-0">
      <MarketWorkspaceTabs label="行情研究视图" views={views} pageNavigation />
      <TabsContent value="validation" forceMount className="mt-4 data-[state=inactive]:hidden">
        {view.value === "validation" || visitedValidation ? <Validation /> : null}
      </TabsContent>
      <TabsContent value="simulation" className="mt-4">
        <Card className="shadow-none"><CardContent><MarketOpportunitySimulator /></CardContent></Card>
      </TabsContent>
      <TabsContent value="examples" className="mt-4 grid gap-4">
        <MarketEnvironmentExamples />
        <Card className="shadow-none"><CardContent>
          <details onToggle={(event) => setShowCloseExample(event.currentTarget.open)}>
            <summary className="cursor-pointer text-sm font-medium">模拟收盘快照</summary>
            {showCloseExample ? <div className="mt-4"><MarketCloseExample /></div> : null}
          </details>
        </CardContent></Card>
      </TabsContent>
      <TabsContent value="principles" className="mt-4"><Principles /></TabsContent>
    </Tabs>
  </PageStack>;
}
