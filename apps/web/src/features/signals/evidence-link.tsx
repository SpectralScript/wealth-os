"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSession } from "@/features/auth/session-context";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogDescription, DialogTrigger } from "@/components/ui/dialog";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { TextareaField } from "@/components/ui/input-field";
import { LoadingState } from "@/components/ui/feedback-state";
import { createRequestId, getJson } from "@/lib/api/core";
import { readOpportunity, transitionOpportunity } from "@/lib/api/research-opportunities";
import { type Center, path } from "@/features/strategy-center/model";
import { Go } from "@/features/strategy-center/shared";
import { type EventContext, stockSymbol } from "./context";

export function EvidenceLink({ symbol, event }: { symbol: string; event: EventContext }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button type="button" size="sm" variant="outline">
          关联研究
        </Button>
      </DialogTrigger>
      {open && (
        <DialogContent size="form">
          <DialogTitle>{instrumentLink(symbol)} · 关联研究</DialogTitle>
          <DialogDescription>
            仅在同一标的的研究记录中追加人工说明，原有状态、正式证据和订单不变。
          </DialogDescription>
          <ReferenceForm symbol={symbol} event={event} />
        </DialogContent>
      )}
    </Dialog>
  );
}

function ReferenceForm({ symbol, event }: { symbol: string; event: EventContext }) {
  const { user, accessToken } = useSession();
  const cache = useQueryClient();
  const [id, select] = useState("");
  const [text, edit] = useState("");
  const [key, reset] = useState(createRequestId);
  const center = useQuery({
    queryKey: ["strategy-center", user?.id],
    enabled: Boolean(user && accessToken),
    queryFn: ({ signal }) => getJson<Center>(path, accessToken!, signal),
    staleTime: 30000,
  });
  const matches = center.data?.research.filter((r) => stockSymbol(r.symbol) === stockSymbol(symbol)) ?? [];
  const selected = id ? (matches.find((r) => r.id === id)?.id ?? "") : matches[0]?.id;
  const [draftFor, setDraftFor] = useState("");
  const draft = draftFor === selected ? text : "";
  const card = useQuery({
    queryKey: ["research-opportunity", user?.id, selected, null],
    queryFn: ({ signal }) => readOpportunity(accessToken!, selected, null, signal),
    enabled: Boolean(selected && accessToken),
    retry: false,
  });
  const citation = [event.label, symbol, event.day, event.batch, event.reason, event.href]
    .filter(Boolean)
    .join(" · ");
  const reason = citation + "\n" + draft.trim();
  const save = useMutation({
    mutationFn: async () => {
      const item = card.data;
      if (
        !item?.can_manage ||
        item.id !== selected ||
        stockSymbol(item.symbol) !== stockSymbol(symbol) ||
        !draft.trim() ||
        reason.length > 1000
      )
        throw new Error("请重新核对研究机会和说明");
      return transitionOpportunity(
        accessToken!,
        item.id,
        { target: item.state, links: item.links, reason, expected_revision: item.revision },
        key,
      );
    },
    onSuccess: (value) => {
      void cache.invalidateQueries({ queryKey: ["research-opportunity", user?.id, value.id] });
      void cache.invalidateQueries({ queryKey: ["strategy-center", user?.id] });
      void cache.invalidateQueries({ queryKey: ["opportunity-queue", user?.id] });
    },
  });
  if (save.isSuccess)
    return <Go href={"/research/daily?opportunity=" + save.data.id}>引用已保存，查看研究记录</Go>;
  if (id && !selected)
    return (
      <Button
        variant="outline"
        onClick={() => {
          select("");
          edit("");
          reset(createRequestId());
        }}
      >
        原机会已不可用，重新选择
      </Button>
    );
  if (center.isError) return <ApiErrorAlert error={center.error} />;
  if (center.isPending) return <LoadingState>正在读取研究机会</LoadingState>;
  if (!matches.length) return <Go href="/research/daily">暂无同标的未结机会，进入日常研究</Go>;
  return (
    <FieldGroup>
      <p className="text-sm [overflow-wrap:anywhere]">{citation}</p>
      <SelectField
        label="研究机会"
        value={selected}
        disabled={save.isPending}
        onChange={(v) => {
          select(v);
          edit("");
          reset(createRequestId());
          save.reset();
        }}
        options={matches.map((r) => ({ value: r.id, label: r.title }))}
      />
      {card.isError ? (
        <ApiErrorAlert error={card.error} onRetry={() => void card.refetch()} />
      ) : card.isPending ? (
        <LoadingState>核对权限与版本</LoadingState>
      ) : card.data.can_manage ? (
        <>
          <TextareaField
            label="支持或反驳假设的理由"
            value={draft}
            disabled={save.isPending}
            maxLength={Math.max(0, 999 - citation.length)}
            onChange={(e) => {
              setDraftFor(selected);
              edit(e.target.value);
              reset(createRequestId());
            }}
          />
          <Button
            type="button"
            disabled={!draft.trim() || save.isPending || card.isFetching || reason.length > 1000}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "保存中…" : "确认追加引用"}
          </Button>
          {save.isError && <ApiErrorAlert error={save.error} onRetry={() => void card.refetch()} />}
        </>
      ) : (
        <p>当前机会只读</p>
      )}
      <Go href={"/research/daily?opportunity=" + selected}>查看证据与人工决策入口</Go>
    </FieldGroup>
  );
}
