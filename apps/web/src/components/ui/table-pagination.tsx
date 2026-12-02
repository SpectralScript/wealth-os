"use client";

import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export function PagePagination({ label, page, hasNext, description, disabled, onPageChange }: {
  label: string;
  page: number;
  hasNext: boolean;
  description?: React.ReactNode;
  disabled?: boolean;
  onPageChange: (page: number) => void;
}) {
  return <nav aria-label={`${label}分页`} className="flex min-w-0 flex-wrap items-center justify-between gap-2 border-t pt-3">
    <span className="text-sm tabular-nums text-muted-foreground" role="status">{description ?? `第 ${page + 1} 页`}</span>
    <div className="flex flex-wrap gap-2">
      <Button type="button" size="sm" variant="outline" disabled={!page || disabled} onClick={() => onPageChange(page - 1)}>上一页</Button>
      <Button type="button" size="sm" variant="outline" disabled={!hasNext || disabled} onClick={() => onPageChange(page + 1)}>下一页</Button>
    </div>
  </nav>;
}

const defaultSizes = [10, 15, 25, 50, 100];

export function TablePagination({ label, page, pageCount, pageSize, total, pageSizeOptions = defaultSizes, disabled, onPageChange, onPageSizeChange }: {
  label?: string;
  page: number;
  pageCount: number;
  pageSize: number;
  total: number;
  pageSizeOptions?: readonly number[];
  disabled?: boolean;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
}) {
  const jumpId = useId();
  const sizeId = useId();
  const [draft, setDraft] = useState("");
  const go = (nextPage: number) => { setDraft(""); onPageChange(nextPage); };
  return <nav aria-label={label ? `${label}分页` : "表格分页"}
    className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t px-3 py-2 text-xs text-muted-foreground">
    <span role="status" className="whitespace-nowrap tabular-nums">
      {disabled ? "正在读取…" : `${page * pageSize + 1}–${Math.min((page + 1) * pageSize, total)} / ${total} 条`}
      <span className="sr-only">，第 {page + 1} 页，共 {pageCount} 页</span>
    </span>
    <FieldGroup className="w-auto">
      <Field orientation="horizontal" className="w-auto items-center gap-1.5">
        <FieldLabel htmlFor={sizeId} className="whitespace-nowrap text-xs">每页</FieldLabel>
        <Select value={String(pageSize)} disabled={disabled} onValueChange={(value) => { setDraft(""); onPageSizeChange(Number(value)); }}>
          <SelectTrigger id={sizeId} className="h-8 w-auto tabular-nums"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            {[...new Set([...pageSizeOptions, pageSize])].sort((a, b) => a - b)
              .map(size => <SelectItem key={size} value={String(size)}>{size} 条</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
      </Field>
    </FieldGroup>
    <div className="flex flex-wrap items-center gap-1">
      <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="首页" disabled={!page || disabled}
        onClick={() => go(0)}><ChevronFirst aria-hidden="true" /></Button>
      <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="上一页" disabled={!page || disabled}
        onClick={() => go(page - 1)}><ChevronLeft aria-hidden="true" /></Button>
      <form onSubmit={(event) => {
        event.preventDefault();
        const next = Number(draft || page + 1);
        if (!disabled && Number.isInteger(next) && next >= 1 && next <= pageCount) go(next - 1);
      }}>
        <FieldGroup className="w-auto">
          <Field orientation="horizontal" className="w-auto items-center gap-1.5">
            <FieldLabel htmlFor={jumpId} className="sr-only">跳转到页码</FieldLabel>
            <Input id={jumpId} type="number" inputMode="numeric" min={1} max={pageCount} step={1} required disabled={disabled || pageCount === 1}
              className="h-8 w-14 px-1.5 tabular-nums" placeholder={String(page + 1)} value={draft}
              onChange={(event) => setDraft(event.target.value)} />
            <span aria-hidden="true" className="whitespace-nowrap tabular-nums">/ {pageCount} 页</span>
            <Button type="submit" variant="ghost" size="sm" className="h-8 px-1.5" disabled={!draft || disabled || pageCount === 1}>跳转</Button>
          </Field>
        </FieldGroup>
      </form>
      <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="下一页" disabled={page + 1 >= pageCount || disabled}
        onClick={() => go(page + 1)}><ChevronRight aria-hidden="true" /></Button>
      <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="末页" disabled={page + 1 >= pageCount || disabled}
        onClick={() => go(pageCount - 1)}><ChevronLast aria-hidden="true" /></Button>
    </div>
  </nav>;
}
