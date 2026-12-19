"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { ArrowLeft } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardHeading } from "@/components/ui/card";
import { WorkspaceGroup } from "./page-layout";

type DetailFlowProps = {
  children: ReactNode;
  detail: ReactNode;
  title: string;
  description?: ReactNode;
  backLabel: string;
  onBack: () => void;
  actions?: ReactNode;
  level?: 2 | 3;
};

// 保留列表的筛选和排序。详情在原位接替列表，返回时恢复触发按钮的焦点。
export function DetailFlow({
  children,
  detail,
  title,
  description,
  backLabel,
  onBack,
  actions,
  level = 2,
}: DetailFlowProps) {
  const list = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLElement | null>(null);
  const open = Boolean(detail);
  const previous = useRef(open);
  useEffect(() => {
    if (previous.current === open) return;
    previous.current = open;
    const target = open ? panel.current : trigger.current?.isConnected ? trigger.current : list.current;
    target?.focus({ preventScroll: true });
    target?.scrollIntoView?.({ block: open ? "start" : "nearest" });
  }, [open]);

  return (
    <>
      <div
        ref={list}
        hidden={open}
        tabIndex={-1}
        className="min-w-0 scroll-mt-20 outline-none"
        onFocusCapture={(event) => {
          trigger.current = event.target;
        }}
        onClickCapture={(event) => {
          trigger.current = (event.target as HTMLElement).closest("button, a") ?? trigger.current;
        }}
      >
        <div className="grid min-w-0 gap-[var(--workspace-gap)]">{children}</div>
      </div>
      {open && (
        <section aria-label={title} tabIndex={-1} ref={panel} className="min-w-0 scroll-mt-20 outline-none">
          <WorkspaceGroup>
            <Card>
              <CardHeading
                level={level}
                title={title}
                description={description}
                actions={
                  <>
                    <Button size="sm" variant="outline" onClick={onBack} type="button">
                      <ArrowLeft />
                      {backLabel}
                    </Button>
                    {actions}
                  </>
                }
              />
            </Card>
            {detail}
          </WorkspaceGroup>
        </section>
      )}
    </>
  );
}
