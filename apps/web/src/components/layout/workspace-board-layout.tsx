import type { ReactNode, Ref } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

import styles from "./workspace-board-layout.module.css";

export function WorkspaceBoardFrame({ title, description, actions, navigation, children }: {
  title: string;
  description?: string;
  actions?: ReactNode;
  navigation?: ReactNode;
  children: ReactNode;
}) {
  return <PageStack className={styles.workspace}>
    <Card className="gap-0 overflow-hidden">
      <PageHeader surface="plain" title={title} description={description} actions={actions}
        className={cn(styles.pageHeader, "px-[var(--panel-inset)] py-4 sm:py-5")} />
      {navigation ? <div className="border-t border-border/70 px-[var(--panel-inset)]">
        {navigation}
      </div> : null}
    </Card>
    {children}
  </PageStack>;
}

export function WorkspaceBoardHeader({ title, id, meta, description, actions, headingRef, headingLevel = 2 }: {
  title: string;
  id?: string;
  meta?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  headingRef?: Ref<HTMLHeadingElement>;
  headingLevel?: 2 | 3;
}) {
  const Heading = headingLevel === 3 ? "h3" : "h2";
  return <CardHeader layout="toolbar">
    <div className="grid min-w-0 gap-1">
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
        <CardTitle asChild><Heading id={id} ref={headingRef} tabIndex={headingRef ? -1 : undefined} className="scroll-mt-24">{title}</Heading></CardTitle>
        {meta ? <span className="text-xs font-normal tabular-nums text-muted-foreground sm:border-l sm:border-border sm:pl-3">{meta}</span> : null}
      </div>
      {description ? <CardDescription>{description}</CardDescription> : null}
    </div>
    {actions ? <div className="flex min-h-10 min-w-0 flex-wrap items-center gap-2">{actions}</div> : null}
  </CardHeader>;
}
