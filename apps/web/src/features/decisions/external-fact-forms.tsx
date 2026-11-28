"use client";

import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { createRequestId } from "@/lib/api/core";
import { confirmStatement, reverseStatement, uploadStatement, type BatchDetail, type FactUpload } from "@/lib/api/external-facts";

export function UploadStatementDialog({ token, portfolio, account, onSaved }: {
  token: string; portfolio: string; account: string; onSaved: (batch: BatchDetail) => void;
}) {
  const [open, setOpen] = useState(false);
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button variant="outline">导入离线账单</Button></DialogTrigger>
    <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>导入离线账单</DialogTitle>
        <DialogDescription>选用 UTF-8 CSV 或粘贴账单内容。导入完成后先核对差异，再人工确认。</DialogDescription>
      </DialogHeader>
      <UploadForm token={token} portfolio={portfolio} account={account} onSaved={(batch) => { setOpen(false); onSaved(batch); }} />
    </DialogContent>
  </Dialog>;
}

function UploadForm({ token, portfolio, account, onSaved }: {
  token: string; portfolio: string; account: string; onSaved: (batch: BatchDetail) => void;
}) {
  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [reading, setReading] = useState(false);
  const [readError, setReadError] = useState<Error>();
  const [key] = useState(createRequestId);
  const mutation = useMutation({ mutationFn: (input: FactUpload) => uploadStatement(token, input, key), onSuccess: onSaved });
  const disabled = reading || mutation.isPending;
  async function readFile(file: File | undefined) {
    if (!file) return;
    setReading(true);
    setReadError(undefined);
    try {
      if (file.size > 800_000) throw new Error("文件超出离线账单大小上限。");
      const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
      if (text.length > 200_000) throw new Error("账单最多支持 20 万字符。");
      setName(file.name.slice(0, 160));
      setContent(text);
    } catch {
      setReadError(new Error("请提供大小合适的 UTF-8 CSV，也可粘贴文字。"));
    } finally {
      setReading(false);
    }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate({ portfolio_id: portfolio, account_id: account, source_file_name: name, csv_content: content });
  }
  return <form className="flex flex-col gap-4" onSubmit={submit}>
    <FieldGroup>
      <Field><FieldLabel htmlFor="fact-upload-file">选择 CSV 文件</FieldLabel>
        <Input id="fact-upload-file" type="file" accept=".csv,text/csv" disabled={disabled}
          onChange={(event) => void readFile(event.target.files?.[0])} /></Field>
      <Field><FieldLabel htmlFor="fact-file-name">来源文件名</FieldLabel>
        <Input id="fact-file-name" value={name} onChange={(event) => setName(event.target.value)} required maxLength={160} disabled={disabled} /></Field>
      <Field><FieldLabel htmlFor="fact-csv-content">CSV 原文</FieldLabel>
        <Textarea id="fact-csv-content" value={content} onChange={(event) => setContent(event.target.value)} required maxLength={200_000} rows={8} disabled={disabled} /></Field>
    </FieldGroup>
    {readError ? <ApiErrorAlert error={readError} /> : null}
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    <Button type="submit" disabled={disabled || !name.trim() || !content.trim()} className="w-fit">
      {mutation.isPending ? "正在核对" : "保存并核对"}
    </Button>
  </form>;
}

export function StatementDecisionDialog({ token, batch, action, onSaved }: {
  token: string; batch: BatchDetail; action: "confirm" | "reverse"; onSaved: (batch: BatchDetail) => void;
}) {
  const [open, setOpen] = useState(false);
  const title = action === "confirm" ? "确认入账" : "冲销批次";
  const warning = action === "confirm" && batch.warning_count > 0;
  const [acknowledged, setAcknowledged] = useState(false);
  const request = useMutation({
    mutationFn: (reason: string) => {
      const decision = { reason, expected_version: batch.review_version, acknowledge_differences: acknowledged };
      return action === "confirm" ? confirmStatement(token, batch, decision) : reverseStatement(token, batch, decision);
    },
    onSuccess: (value) => { setOpen(false); onSaved(value); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!warning || acknowledged) request.mutate(String(new FormData(event.currentTarget).get("reason")));
  }
  return <Dialog open={open} onOpenChange={(next) => {
    if (request.isPending) return;
    if (next) { request.reset(); setAcknowledged(false); }
    setOpen(next);
  }}>
    <DialogTrigger asChild><Button variant={action === "confirm" ? "default" : "outline"}>{title}</Button></DialogTrigger>
    <DialogContent>
      <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>
        {action === "confirm" ? "按已核对的券商记录更新账户现金、持仓和成本批次，保存确认回执。"
          : "最新批次可追加相反流水，恢复确认前的账本。原始记录与确认回执保留。"}
      </DialogDescription></DialogHeader>
      <form className="flex flex-col gap-4" onSubmit={submit}>
        <FieldGroup>
          <Field><FieldLabel htmlFor="statement-reason">复核理由</FieldLabel>
            <Textarea id="statement-reason" name="reason" required maxLength={1000} disabled={request.isPending} /></Field>
          {warning ? <Field orientation="horizontal" className="items-start">
            <Checkbox id="statement-differences" checked={acknowledged} disabled={request.isPending}
              onCheckedChange={(checked) => setAcknowledged(checked === true)} />
            <FieldLabel htmlFor="statement-differences">已核对差异并确认采用实际金额</FieldLabel>
          </Field> : null}
        </FieldGroup>
        {request.isError ? <ApiErrorAlert error={request.error} /> : null}
        <Button type="submit" disabled={request.isPending || (warning && !acknowledged)}
          variant={action === "reverse" ? "destructive" : "default"} className="w-fit">保存{action === "reverse" ? "冲销" : "确认"}</Button>
      </form>
    </DialogContent>
  </Dialog>;
}
