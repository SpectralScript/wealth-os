import { Info, TriangleAlert } from "lucide-react";
import Link from "next/link";
import type { MouseEventHandler, ReactNode, Ref } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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

export function WorkspaceBoardNotice({ children, action, tone = "warning" }: {
  children: ReactNode; action?: ReactNode; tone?: "warning" | "info";
}) {
  const Icon = tone === "warning" ? TriangleAlert : Info;
  return <Alert role="status" className={cn("rounded-none border-0 border-b border-border px-[var(--card-inset,var(--panel-inset))] py-2.5",
    tone === "warning" ? "bg-warning/10" : "bg-accent/45")}>
    <AlertDescription className="flex flex-wrap items-center justify-between gap-2 text-xs">
      <div className="flex min-w-0 items-start gap-2 leading-relaxed">
        <Icon aria-hidden="true" className={cn("mt-0.5 size-3.5 shrink-0", tone === "warning" ? "text-warning" : "text-primary")} />
        <span>{children}</span>
      </div>
      {action}
    </AlertDescription>
  </Alert>;
}

export function WorkspaceBoardHighlights({ items, className }: {
  items: { label: string; value: ReactNode; detail?: ReactNode }[];
  className?: string;
}) {
  return <dl className={cn("grid min-w-0 grid-cols-2 gap-px overflow-hidden bg-border/70 max-sm:[&>div:last-child:nth-child(odd)]:col-span-2", className)}>
    {items.map(({ label, value, detail }) => <div key={label} className={cn(styles.highlight, "grid min-w-0 content-start gap-1 px-3 py-2.5 sm:px-4")}>
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="min-w-0 break-words text-lg font-semibold leading-snug tracking-tight tabular-nums">{value}</dd>
      {detail ? <dd className="text-xs leading-snug text-muted-foreground">{detail}</dd> : null}
    </div>)}
  </dl>;
}

export function WorkspaceBoardName({ name, context, onOpen, actions, link }: {
  name: string;
  context?: ReactNode;
  onOpen?: MouseEventHandler<HTMLButtonElement>;
  actions?: ReactNode;
  link?: { href: string; label?: string; onClick?: MouseEventHandler<HTMLAnchorElement> };
}) {
  const classes = "h-auto min-h-6 max-w-full whitespace-normal p-0 text-left font-semibold";
  return <div className="grid min-w-0 gap-0.5 py-0.5">
    <div className="flex min-w-0 flex-wrap items-center gap-x-1 gap-y-0.5 sm:gap-x-2">
      {link ? <Button asChild variant="link" size="sm" className={classes}>
        <Link href={link.href} prefetch={false} onClick={link.onClick} aria-label={link.label} aria-haspopup="dialog">{name}</Link>
      </Button> : <Button type="button" variant="link" size="sm" aria-haspopup="dialog" disabled={!onOpen}
        className={classes} onClick={onOpen}>{name}</Button>}
      {actions ? <span role="group" aria-label={`${name}操作`} className="flex shrink-0 items-center gap-0.5">{actions}</span> : null}
    </div>
    {context ? <div className="break-words text-xs font-normal leading-snug text-muted-foreground"
      title={typeof context === "string" ? context : undefined}>
      {typeof context === "string" ? <span className="block truncate">{context}</span> : context}
    </div> : null}
  </div>;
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
