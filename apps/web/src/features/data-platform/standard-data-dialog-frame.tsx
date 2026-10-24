import { useRef } from "react";
import type { ReactNode, RefObject } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

type StandardDataDialogSize = "compact" | "default" | "wide";

const widthBySize: Record<StandardDataDialogSize, string> = {
  compact: "w-[min(720px,calc(100vw-2rem))]",
  default: "w-[min(880px,calc(100vw-2rem))]",
  wide: "w-[min(1120px,calc(100vw-2rem))]",
};

export function StandardDataDialogFrame({
  children,
  description,
  size = "default",
  returnFocusRef,
  surface = "frame",
  title,
}: {
  children: ReactNode;
  description: ReactNode;
  size?: StandardDataDialogSize;
  returnFocusRef?: RefObject<HTMLElement | null>;
  surface?: "child" | "frame";
  title: ReactNode;
}) {
  const contentRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  return (
    <DialogContent
      className={cn(
        "flex max-h-[calc(100dvh-2rem)] max-w-none flex-col gap-0 overflow-clip p-0",
        widthBySize[size],
      )}
      onOpenAutoFocus={(event) => {
        event.preventDefault();
        if (scrollRef.current) {
          scrollRef.current.scrollTop = 0;
        }
        contentRef.current?.focus();
      }}
      onCloseAutoFocus={(event) => {
        if (returnFocusRef?.current?.isConnected) {
          event.preventDefault();
          returnFocusRef.current.focus({ preventScroll: true });
        }
      }}
      ref={contentRef}
    >
      <DialogHeader className="shrink-0 border-b bg-muted/30 px-5 py-5 pr-12 text-left sm:px-6">
        <Badge className="w-fit" variant="secondary">
          标准数据
        </Badge>
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription className="max-w-3xl leading-6">
          {description}
        </DialogDescription>
      </DialogHeader>
      <div
        className="min-h-0 flex-1 overflow-y-auto bg-muted/30 p-4 sm:p-6"
        ref={scrollRef}
      >
        {surface === "frame" ? (
          <Card data-standard-data-dialog-surface="frame">
            <CardContent className="p-4 sm:p-6">{children}</CardContent>
          </Card>
        ) : (
          children
        )}
      </div>
    </DialogContent>
  );
}

export function StandardDataFact({
  children,
  className,
  label,
  mono = false,
}: {
  children: ReactNode;
  className?: string;
  label: string;
  mono?: boolean;
}) {
  return (
    <div className={cn("h-full rounded-lg border bg-background p-4", className)}>
      <dl className="grid min-h-16 grid-rows-[auto_1fr] gap-2">
        <dt className="text-xs font-medium leading-4 text-muted-foreground">{label}</dt>
        <dd
          className={cn(
            "min-w-0 self-start break-words text-sm font-semibold leading-5",
            mono && "font-mono font-medium",
          )}
        >
          {children}
        </dd>
      </dl>
    </div>
  );
}

export function StandardDataCodeExample({
  code,
  label,
  onCopy,
}: {
  code: string;
  label: string;
  onCopy: () => void;
}) {
  return (
    <Card className="min-w-0">
      <CardHeader className="flex-row items-center justify-between gap-3 pb-3">
        <CardTitle className="text-base">{label}</CardTitle>
        <Button onClick={onCopy} size="sm" type="button" variant="outline">
          复制
        </Button>
      </CardHeader>
      <CardContent>
        <pre className="max-h-80 overflow-auto rounded-lg bg-muted/50 p-4 font-mono text-xs leading-5">
          {code}
        </pre>
      </CardContent>
    </Card>
  );
}
