"use client";

import { ChevronDown, CircleHelp, Search, SlidersHorizontal, X } from "lucide-react";
import { useId, useRef, useState, type ReactNode, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export function WorkspaceBoardChoices<Value extends string>({ label, value, options, onChange }: {
  label: string;
  value?: Value;
  options: readonly { value: Value; label: string; icon?: ReactNode }[];
  onChange: (value: Value) => void;
}) {
  return <div role="group" aria-label={label} className="inline-flex max-w-full flex-wrap items-center gap-0.5 rounded-md bg-muted p-0.5">
    {options.map((option) => <Button key={option.value} type="button" variant="ghost" size="sm" aria-pressed={option.value === value} className="gap-1.5 px-2 text-muted-foreground aria-pressed:bg-card aria-pressed:text-primary aria-pressed:shadow-sm sm:px-2.5"
      onClick={() => onChange(option.value)}>{option.icon}{option.label}</Button>)}
  </div>;
}

export function WorkspaceBoardResultsBar({ status, actions }: { status?: ReactNode; actions?: ReactNode }) {
  if (!status && !actions) return null;
  return <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border bg-muted/35 px-[var(--card-inset,var(--panel-inset))] py-1.5 last:border-b-0">
    {status ? <div role="status" className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 py-0.5 text-xs leading-relaxed tabular-nums text-muted-foreground">{status}</div> : null}
    {actions ? <div className="ml-auto flex min-w-0 flex-wrap items-center gap-2">{actions}</div> : null}
  </div>;
}

export function WorkspaceBoardInfo({ label, title = label, wide = false, align = "end", triggerLabel, triggerClassName, children }: {
  label: string;
  title?: string;
  wide?: boolean;
  align?: "start" | "center" | "end";
  triggerLabel?: string;
  triggerClassName?: string;
  children: ReactNode;
}) {
  return <Popover>
    <PopoverTrigger asChild><Button type="button" variant="ghost" size="sm" aria-label={triggerLabel} className={cn("h-8 gap-1.5 px-2 text-xs", triggerClassName)}>
      <CircleHelp aria-hidden="true" />{label}
    </Button></PopoverTrigger>
    <PopoverContent align={align} collisionPadding={12} aria-label={title} className={cn("grid max-h-[min(70dvh,var(--radix-popover-content-available-height))] w-[min(22rem,calc(100vw-2rem))] gap-2 overflow-y-auto text-sm leading-relaxed", wide && "w-[min(27rem,calc(100vw-2rem))]")}>
      {children}
    </PopoverContent>
  </Popover>;
}

type Filter = { id: string; label: string; remove: () => void };
type SearchField = {
  label: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
  maxLength?: number;
  lookup?: () => void;
  inputRef?: Ref<HTMLInputElement>;
};

export function WorkspaceBoardControls({ search, scope, filters, actions, status, statusActions }: {
  search?: SearchField;
  scope?: ReactNode;
  filters?: { content: ReactNode; active: Filter[]; clear: () => void };
  actions?: ReactNode;
  status?: ReactNode;
  statusActions?: ReactNode;
}) {
  const searchId = useId();
  const filterId = useId();
  const filterTrigger = useRef<HTMLButtonElement>(null);
  const [expanded, setExpanded] = useState(false);
  function clearFilter(clear: () => void) {
    filterTrigger.current?.focus({ preventScroll: true });
    clear();
  }
  return <>
    <div className="grid min-w-0 gap-2 border-b border-border px-[var(--card-inset,var(--panel-inset))] py-2.5 last:border-b-0">
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        {search ? <form role="search" aria-label={search.label} className="min-w-0 flex-1 basis-36 sm:max-w-64"
          onSubmit={(event) => { event.preventDefault(); search.lookup?.(); }}>
          <FieldGroup layout="toolbar" className="flex-nowrap">
            <Field className="min-w-0 flex-1">
              <FieldLabel htmlFor={searchId} className="sr-only">{search.label}</FieldLabel>
              <div className="relative min-w-0">
                <Search aria-hidden="true" className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input ref={search.inputRef} id={searchId} type="search" className="h-9 ps-9" placeholder={search.placeholder} value={search.value} maxLength={search.maxLength}
                  onChange={(event) => search.onChange(event.target.value)} />
              </div>
            </Field>
            {search.lookup ? <Button type="submit" variant="outline" size="sm" className="shrink-0">
              <Search aria-hidden="true" />按代码查看
            </Button> : null}
          </FieldGroup>
        </form> : null}
        {filters ? <Button ref={filterTrigger} type="button" size="sm" variant="outline" aria-expanded={expanded} aria-controls={filterId}
          className={cn("shrink-0 gap-1.5", (expanded || filters.active.length > 0) && "border-primary bg-accent text-primary")}
          onClick={() => setExpanded(!expanded)}>
          <SlidersHorizontal aria-hidden="true" />筛选
          {filters.active.length ? <span aria-label={`${filters.active.length} 个已应用`} className="font-semibold tabular-nums">{filters.active.length}</span> : null}
          <ChevronDown aria-hidden="true" className={cn("size-3", expanded && "rotate-180")} />
        </Button> : null}
        {scope}
        {actions ? <div className={cn("min-w-0 max-w-full sm:ml-auto", search && "max-sm:basis-full")}>{actions}</div> : null}
      </div>
      {filters?.active.length ? <div role="group" aria-label="已应用的筛选" className="flex min-w-0 flex-wrap items-center gap-1.5">
        {filters.active.map(({ id, label, remove }) => <Button key={id} type="button" variant="secondary" size="sm"
          aria-label={`移除筛选 ${label}`} className="h-7 min-w-0 max-w-full gap-1 rounded-full px-2 text-xs font-normal" onClick={() => clearFilter(remove)}>
          <span className="truncate">{label}</span><X aria-hidden="true" className="size-3 shrink-0" />
        </Button>)}
        {filters.active.length > 1 ? <Button type="button" variant="outline" size="sm" className="px-2"
          onClick={() => clearFilter(filters.clear)}>清除全部筛选</Button> : null}
      </div> : null}
      {filters ? <section id={filterId} hidden={!expanded} aria-label="筛选条件"
        className="min-w-0 rounded-md border border-border bg-muted/25 px-3 py-2.5">
        {filters.content}
      </section> : null}
    </div>
    <WorkspaceBoardResultsBar status={status} actions={statusActions} />
  </>;
}
