"use client";

import { PagedItems } from "@/components/ui/paged-items";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { marketWorkspaces } from "@/components/layout/main-navigation";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { fetchInstrumentResearchIdentity } from "@/lib/api/market";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { InstrumentRead } from "@/types/market";

import { capabilityLabels, tradingAccessLabels } from "./financial-object-labels";

export function InstrumentResearchIdentity({ instrument, token }: {
  instrument: InstrumentRead;
  token: string;
}) {
  const id = useId();
  const latestDate = todayChinaIsoDate();
  const [date, setDate] = useState(todayChinaIsoDate);
  const [asOf, setAsOf] = useState("");
  const query = useQuery({
    queryKey: ["research-instruments", instrument.id, "membership", asOf],
    queryFn: ({ signal }) => fetchInstrumentResearchIdentity(token, instrument.id, asOf, signal),
    enabled: Boolean(asOf),
    staleTime: 60_000,
  });
  const object = instrument.research_object;
  if (!object) return null;
  const workspace = object.role === "index" ? marketWorkspaces.indices : marketWorkspaces.instruments;
  return <Card>
    <CardHeader className="flex flex-wrap items-center justify-between gap-2">
      <CardTitle>研究对象与历史归属</CardTitle>
      <Button asChild size="sm" variant="outline"><Link href={workspace.href}>返回{workspace.label}</Link></Button>
    </CardHeader>
    <CardContent layout="stack" spacing="compact">
      <InlineGroup align="stretch">
        <Badge variant="outline">{tradingAccessLabels[object.trading_access]}</Badge>
        {object.capabilities.filter((item) => item !== "tradable").map((item) => (
          <Badge variant="secondary" key={item}>{capabilityLabels[item]}</Badge>
        ))}
      </InlineGroup>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (date === asOf) void query.refetch();
        else setAsOf(date);
      }}>
        <FieldGroup className="flex-row flex-wrap items-end gap-2">
          <Field className="w-44">
            <FieldLabel htmlFor={id}>历史观察日</FieldLabel>
            <DatePicker id={id} aria-label="历史观察日" value={date} onChange={setDate} maxDate={latestDate} />
          </Field>
          <Button type="submit" variant="outline" disabled={!date || query.isFetching}>查询行业归属</Button>
        </FieldGroup>
      </form>
      {asOf && (query.isPending ? <LoadingState>正在核对历史行业归属</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        : <>
          <p className="text-sm text-muted-foreground">
            查询 {query.data.as_of} 当日有效的行业归属，资料须在 {formatChinaDateTime(query.data.known_at)} 前已可获取。
          </p>
          {query.data.memberships.length ? <PagedItems items={query.data.memberships} label="历史行业归属">{(visible) => (
            <Table aria-label="历史行业归属">
              <TableColumns columns={["行业", "分类", "有效区间", "来源证据"]} />
              <TableBody>{visible.map((row) => <TableRow key={row.evidence_id}>
                <TableCell>{row.object.name}<span className="block text-xs text-muted-foreground">{row.object.code}</span></TableCell>
                <TableCell>{row.object.namespace} · {row.level} 级{row.scheme_version ? ` · ${row.scheme_version}` : ""}</TableCell>
                <TableCell className="whitespace-nowrap">{row.valid_from} 至 {row.valid_to ?? "开放"}</TableCell>
                <TableCell>
                  <details>
                    <summary className="cursor-pointer">{row.provider}</summary>
                    <p>可知于 {formatChinaDateTime(row.known_at)}</p>
                    <p>录入于 {formatChinaDateTime(row.ingested_at)}</p>
                    <p className="break-all">{row.source_hash}</p>
                  </details>
                </TableCell>
              </TableRow>)}</TableBody>
            </Table>
          )}</PagedItems> : <EmptyState title="该日期暂无可核实的行业归属" />}
        </>)}
    </CardContent>
  </Card>;
}
