import Link from "next/link";

import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";

export function FoundationCreationWorkspace({
  backHref,
  boundary,
  description,
  title,
}: {
  backHref: string;
  boundary: string;
  description: string;
  title: string;
}) {
  return (
    <PageStack>
      <header className="border-b border-border pb-6">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground sm:text-base">{description}</p>
      </header>
      <Card>
        <CardHeader>
          <CardTitle>创建流程框架</CardTitle>
          <CardDescription>页面和恢复路径已经建立，表单契约将在对应功能实现后接入。</CardDescription>
        </CardHeader>
        <CardContent>
          <EmptyState
            actionItems={[
              { href: backHref, label: "返回模块" },
              { href: "/home#investment-cycle", label: "查看投资闭环", variant: "outline" },
            ]}
            title="等待领域创建契约"
          >
            后续实现必须接入服务端权限、草稿、校验、幂等、成功回执和失败恢复；当前不提供无效提交按钮。
          </EmptyState>
        </CardContent>
      </Card>
      <Alert>
        <AlertTitle>事实边界</AlertTitle>
        <AlertDescription>{boundary}</AlertDescription>
      </Alert>
      <Button asChild className="w-fit" variant="ghost"><Link href={backHref}>返回模块</Link></Button>
    </PageStack>
  );
}
