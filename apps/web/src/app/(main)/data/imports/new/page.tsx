import Link from "next/link";

import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";

export default function NewDataImportPage() {
  return (
    <PageStack>
      <header className="border-b border-border pb-6">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">导入离线文件</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground sm:text-base">
          统一承接历史账单、组合期初事实和后续外部事实文件，先预览、校验，再由用户确认应用。
        </p>
      </header>
      <Card>
        <CardHeader>
          <CardTitle>导入向导框架</CardTitle>
          <CardDescription>统一导入契约负责文件校验、事实写入与组合对账之间的稳定边界。</CardDescription>
        </CardHeader>
        <CardContent>
          <EmptyState
            actionItems={[
              { href: "/data", label: "返回数据管理" },
              { href: "/portfolio", label: "查看组合框架", variant: "outline" },
            ]}
            title="等待统一导入契约接入"
          >
            页面不会直接应用未知文件。后续实现必须覆盖文件 hash、格式识别、预览、整批阻断、幂等、确认和恢复证据。
          </EmptyState>
        </CardContent>
      </Card>
      <Alert>
        <AlertTitle>安全边界</AlertTitle>
        <AlertDescription>这里只处理用户主动提供的离线文件，不连接券商，也不接收券商登录凭据。</AlertDescription>
      </Alert>
      <Button asChild className="w-fit" variant="outline">
        <Link href="/home#investment-cycle">查看投资闭环</Link>
      </Button>
    </PageStack>
  );
}
