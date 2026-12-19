"use client";

import { CardGrid } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";

export function ResearchStrategyPanel() {
  return (
    <ContentLayout>
      <Alert>
        <AlertDescription>
          WealthOS 历史策略、信号、研究运行与回测 ORM 已物理退役。量化计算事实由
          WealthQuant 独立保存，WealthOS 仅通过正式 Gateway 编排和展示结果。
        </AlertDescription>
      </Alert>
      <CardGrid aria-label="退出评估" layout="pair">
        <Card>
          <CardContent className="flex h-full flex-col gap-3 p-5">
            <div className="flex items-center justify-between gap-3">
              <p className="font-medium text-foreground">量化实验与回测</p>
              <StatusPill tone="ok">WealthQuant 权威</StatusPill>
            </div>
            <p className="text-sm text-muted-foreground">
              使用固定数据快照运行实验、训练和回测，并读取内容寻址的结果制品。
            </p>
            <Button asChild className="mt-auto w-full">
              <Link href="/quant/experiments">进入实验与回测</Link>
            </Button>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex h-full flex-col gap-3 p-5">
            <div className="flex items-center justify-between gap-3">
              <p className="font-medium text-foreground">量化项目</p>
              <StatusPill tone="neutral">平台编排</StatusPill>
            </div>
            <p className="text-sm text-muted-foreground">
              在平台中管理项目上下文和任务，不再创建 WealthOS 内部策略版本。
            </p>
            <Button asChild className="mt-auto w-full" variant="outline">
              <Link href="/quant/projects">查看量化项目</Link>
            </Button>
          </CardContent>
        </Card>
      </CardGrid>
    </ContentLayout>
  );
}
