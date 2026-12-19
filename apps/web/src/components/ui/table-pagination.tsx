"use client";

import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

type Navigation = {
  label?: string;
  page: number;
  disabled?: boolean;
  onPageChange: (page: number) => void;
  renderLink?: (page: number, children: ReactNode) => ReactNode;
  previousLabel?: string;
  nextLabel?: string;
};

type PageSize = {
  pageSize: number;
  pageSizeOptions?: readonly number[];
  onPageSizeChange?: (size: number) => void;
};

type PaginationProps = Navigation & {
  status: ReactNode;
  last: number;
  openEnded?: boolean;
  size?: PageSize;
};

export const defaultPageSizes = [10, 15, 20, 25, 50, 100];

export function TablePagination({ total, pageCount, pageSize, pageSizeOptions, onPageSizeChange, ...props }: Navigation & PageSize & {
  total: number;
  pageCount?: number;
}) {
  const count = Math.max(1, pageCount ?? Math.ceil(total / pageSize));
  const start = props.page * pageSize;
  const status = total ? `${start + 1}–${Math.min(start + pageSize, total)} / ${total} 条` : "共 0 条";
  return <Pagination {...props} last={count - 1} status={status}
    size={{ pageSize, pageSizeOptions, onPageSizeChange }} />;
}

export function Pagination({
  page, label = "表格", status, last, openEnded, size, disabled, onPageChange, renderLink,
  previousLabel = "上一页", nextLabel = "下一页",
}: PaginationProps) {
  const sizeId = useId();
  const start = Math.max(0, Math.min(page - 1, last - 2));
  const pages = Array.from({ length: Math.min(3, last + 1) }, (_, i) => start + i);
  const go = (target: number) => {
    if (!disabled && target >= 0 && target <= last && target !== page) onPageChange(target);
  };
  function control(target: number, name: string, content: ReactNode, numbered = false) {
    const current = target === page;
    const inactive = disabled || current || target < 0 || target > last;
    const link = renderLink && !inactive ? renderLink(target, content) : null;
    return <Button key={name} type="button" variant={numbered && current ? "default" : "outline"}
      size="icon" className="h-9 w-auto min-w-8 px-1.5 tabular-nums sm:h-8 aria-[current=page]:opacity-100"
      data-page-number={numbered || undefined} aria-label={name} aria-current={numbered && current ? "page" : undefined}
      asChild={!!link} disabled={inactive} onClick={link ? undefined : () => go(target)}>
      {link ?? content}
    </Button>;
  }
  return <nav data-slot="pagination" aria-label={`${label}分页`} aria-busy={disabled}
    className="flex w-full min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t px-2 py-2 text-sm">
    <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2">
      <span role="status" className="tabular-nums text-muted-foreground">
        {disabled ? "正在读取…" : status}
      </span>
      {size?.onPageSizeChange ? <FieldGroup className="w-auto">
        <Field orientation="horizontal" className="w-auto items-center gap-1.5">
          <FieldLabel htmlFor={sizeId} className="whitespace-nowrap text-sm">每页</FieldLabel>
          <Select value={String(size.pageSize)} disabled={disabled} onValueChange={(value) => size.onPageSizeChange?.(Number(value))}>
            <SelectTrigger id={sizeId} className="h-9 w-auto tabular-nums sm:h-8"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              {[...new Set([...(size.pageSizeOptions ?? defaultPageSizes), size.pageSize])].sort((a, b) => a - b)
                .map((value) => <SelectItem key={value} value={String(value)}>{value} 条</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup> : null}
    </div>
    <div className="flex min-w-0 flex-wrap items-center gap-1">
      {control(0, "首页", <ChevronFirst aria-hidden />)}
      {control(page - 1, previousLabel, <ChevronLeft aria-hidden />)}
      {pages.map((index) => control(index, `第 ${index + 1} 页`, index + 1, true))}
      {control(page + 1, nextLabel, <ChevronRight aria-hidden />)}
      {!openEnded && control(last, "末页", <ChevronLast aria-hidden />)}
    </div>
    {last > 0 && <Jump key={`${page}-${last}-${size?.pageSize}`} page={page} last={last}
      openEnded={openEnded} disabled={disabled} onPageChange={go} />}
  </nav>;
}

function Jump({ page, last, openEnded, disabled, onPageChange }: Navigation & { last: number; openEnded?: boolean }) {
  const id = useId();
  const [draft, setDraft] = useState("");
  const value = Number(draft);
  const valid = /^\d+$/.test(draft) && value > 0 && value <= last + 1;
  const jump = () => {
    if (!valid || disabled) return;
    setDraft("");
    onPageChange(value - 1);
  };
  return <FieldGroup className="w-auto">
    <Field orientation="horizontal" className="w-auto items-center gap-1.5">
      <FieldLabel htmlFor={id} className="sr-only">跳转到页码</FieldLabel>
      {/* 页码不参与外层业务表单校验。 */}
      <Input id={id} form={id + "-pagination"} type="number" inputMode="numeric" min={1} max={last + 1} step={1} disabled={disabled}
        aria-invalid={!!draft && !valid} aria-describedby={id + "-range"}
        className="h-9 w-14 px-1 text-center tabular-nums placeholder:text-foreground sm:h-8"
        placeholder={String(page + 1)} value={draft} onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") { event.preventDefault(); jump(); }
          if (event.key === "Escape" && draft) { event.stopPropagation(); setDraft(""); }
        }} />
      <span id={id + "-range"} className="whitespace-nowrap tabular-nums text-muted-foreground">
        {openEnded ? `可到第 ${last + 1} 页` : `/ ${last + 1} 页`}
      </span>
      <Button type="button" variant="outline" size="sm" disabled={!valid || disabled} onClick={jump}>跳转</Button>
    </Field>
  </FieldGroup>;
}

// 选项追加时保留已选择的对象，避免切页后选项从表单中消失。
export function LoadMore({ query, label, disabled }: {
  query: { hasNextPage: boolean; isFetchingNextPage: boolean; isFetching?: boolean; fetchNextPage: () => unknown };
  label: string;
  disabled?: boolean;
}) {
  if (!query.hasNextPage) return null;
  return <Button type="button" size="sm" variant="outline" className="w-fit"
    aria-busy={query.isFetchingNextPage} disabled={disabled || query.isFetching || query.isFetchingNextPage}
    onClick={() => void query.fetchNextPage()}>
    {query.isFetchingNextPage ? "正在读取…" : label}
  </Button>;
}
