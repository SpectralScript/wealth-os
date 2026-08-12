"use client";

import { LockKeyhole, Sparkles } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";

type GlobalAiDrawerProps = {
  contextDetail: string;
  contextTitle: string;
};

export function GlobalAiDrawer({ contextDetail, contextTitle }: GlobalAiDrawerProps) {
  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button aria-label="打开 AI 助手" className="shrink-0" size="sm" variant="outline">
          <Sparkles />
          <span className="hidden sm:inline">AI 助手</span>
        </Button>
      </SheetTrigger>
      <SheetContent className="flex w-full flex-col gap-6 overflow-y-auto sm:max-w-md" side="right">
        <SheetHeader className="pr-8">
          <div className="flex flex-wrap items-center gap-2">
            <SheetTitle>AI 助手</SheetTitle>
            <Badge variant="secondary">能力待接入</Badge>
          </div>
          <SheetDescription>
            当前范围：{contextTitle} · {contextDetail}
          </SheetDescription>
        </SheetHeader>

        <Alert>
          <LockKeyhole />
          <AlertTitle>未向 AI 发送任何数据</AlertTitle>
          <AlertDescription>
            当前抽屉只建立全局入口与隐私边界，不读取页面对象、个人数据或整个工作区。
          </AlertDescription>
        </Alert>

        <div className="space-y-3 rounded-lg border bg-muted/30 p-4 text-sm">
          <h3 className="font-medium text-foreground">后续接入范围</h3>
          <p className="text-muted-foreground">
            AI Gateway、受控上下文、来源引用和候选操作将在后续阶段接入。任何候选都必须展示引用并经本人明确确认，且只能形成相应业务草稿。
          </p>
        </div>
      </SheetContent>
    </Sheet>
  );
}
