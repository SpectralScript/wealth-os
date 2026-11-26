"use client";

import { LockKeyhole, Sparkles } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
          <SheetTitle>AI 助手</SheetTitle>
          <SheetDescription>
            当前范围：{contextTitle} · {contextDetail}
          </SheetDescription>
        </SheetHeader>

        <Alert>
          <LockKeyhole />
          <AlertTitle>AI 助手尚未启用</AlertTitle>
          <AlertDescription>未向 AI 发送任何数据</AlertDescription>
        </Alert>
      </SheetContent>
    </Sheet>
  );
}
