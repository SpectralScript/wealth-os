import { useQuery } from "@tanstack/react-query";
import { useId } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { fetchResearchEvidencePage } from "@/lib/api/research-judgments";

import { evidenceKey, type JudgmentAccess } from "./research-evidence";

export function ResearchFactSelect({ access, value, change, disabled, label }: {
  access: JudgmentAccess; value: string; change: (item: string) => void; disabled: boolean; label: string;
}) {
  const id = useId();
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const evidence = useQuery({ queryKey: [...evidenceKey(access), "page", cursor], retry: false,
    queryFn: ({ signal }) => fetchResearchEvidencePage(access.token, access.id, cursor, signal) });
  const items = (evidence.data?.items ?? []).filter((row) => row.category === "fact" && row.source.state === "available");
  return <Field><FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value} onValueChange={change} disabled={disabled || !items.length}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder="选择同项目可用事实" /></SelectTrigger>
      <SelectContent><SelectGroup>{items.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
    {evidence.isError ? <ApiErrorAlert error={evidence.error} onRetry={() => void evidence.refetch()} /> : null}
    {evidence.data && !items.length ? <FieldDescription>本页暂无可用事实。<a className="underline underline-offset-4" href="#evidence">查看研究证据</a></FieldDescription> : null}
    {evidence.data && (cursor || evidence.data.next_cursor) ? <Pager label="事实证据" path={cursorPath} next={evidence.data.next_cursor}
      onChange={(next) => { change(""); setCursor(next); }} disabled={disabled || evidence.isFetching} /> : null}
  </Field>;
}
