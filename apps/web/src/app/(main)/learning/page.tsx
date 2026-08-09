import type { Metadata } from "next";
import Link from "next/link";

import { PageStack } from "@/components/layout/page-layout";
import { PageIntroCard } from "@/components/layout/page-intro-card";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = {
  title: "学习 | WealthOS",
};

const stages = [
  ["定义能力缺口", "从真实投资、研究或系统任务中记录可观察的困难。"],
  ["学习与练习", "保留来源、理解、练习、反馈和可复现实验证据。"],
  ["真实任务应用", "回到原 WorkflowRun 应用能力，并由 Human 判断是否真正迁移。"],
];

export default function LearningPage() {
  return (
    <PageStack>
      <PageIntroCard
        actions={(
          <Button asChild size="sm">
            <Link href="/workflows">发起 WA-WF-10</Link>
          </Button>
        )}
        actionsLabel="学习工作流入口"
        description="围绕真实任务补足能力缺口；材料数量不是完成证明，真实应用与人工复核才是。"
        title="学习与能力发展"
      />
      <div className="grid gap-4 lg:grid-cols-3">
        {stages.map(([title, description], index) => (
          <Card key={title}>
            <CardHeader>
              <CardDescription>阶段 {index + 1}</CardDescription>
              <CardTitle className="text-lg">{title}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm leading-6 text-muted-foreground">{description}</p>
            </CardContent>
          </Card>
        ))}
      </div>
    </PageStack>
  );
}
