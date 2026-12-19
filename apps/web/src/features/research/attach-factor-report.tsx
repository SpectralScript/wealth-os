"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSession } from "@/features/auth/session-context";
import { addResearchReference, fetchResearchProjects } from "@/lib/api/research-projects";

export function AttachFactorReport({ runId, token, title }: { runId: string; token: string; title: string }) {
  const { user } = useSession();
  const [open, setOpen] = useState(false);
  if (!user?.roles.some((role) => role === "researcher" || role === "admin")) return null;
  const owner = `${user.id}:${[...user.roles].sort().join(",")}`;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button type="button" variant="outline">加入研究项目</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>加入研究项目</DialogTitle>
          <DialogDescription>把这次评估作为量化引用保存，项目可以回查原报告和数据口径。</DialogDescription>
        </DialogHeader>
        {open ? <ProjectPicker key={`${owner}:${runId}`} {...{ owner, runId, token, title }} /> : null}
      </DialogContent>
    </Dialog>
  );
}

function ProjectPicker({ owner, runId, token, title }: { owner: string; runId: string; token: string; title: string }) {
  const queryClient = useQueryClient();
  const selectorId = useId();
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("");
  const projects = useQuery({
    queryKey: ["research-projects", owner, cursor],
    queryFn: ({ signal }) => fetchResearchProjects(token, cursor, signal),
    retry: false,
  });
  const save = useMutation({
    mutationFn: (id: string) => addResearchReference(token, id, { kind: "quant", run_id: runId, title }),
    onSuccess: (_, id) => void queryClient.invalidateQueries({ queryKey: ["research-references", owner, id] }),
  });
  const editable = projects.isSuccess ? projects.data.items.filter((item) => item.can_manage) : [];
  const project = editable.find((item) => item.id === selected);
  const canPage = Boolean(cursor || projects.data?.next_cursor);

  if (save.isSuccess) return (
    <ContentLayout spacing="compact">
      <p role="status" className="text-sm">
        {save.data.state === "available" ? "这份量化引用已保存。" : "项目已有该引用，当前不可用。请前往项目核对引用状态。"}
      </p>
      <Button asChild className="self-start"><Link href={`/research/projects/${encodeURIComponent(save.variables)}#references`}>查看项目中的引用</Link></Button>
    </ContentLayout>
  );

  return (
    <form className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
      event.preventDefault();
      if (project && !projects.isFetching && !save.isPending) save.mutate(project.id);
    }}>
      {projects.isPending ? <LoadingState>正在读取研究项目</LoadingState> : null}
      {projects.isError ? <ApiErrorAlert error={projects.error} onRetry={() => void projects.refetch()} /> : null}
      {projects.isSuccess && !editable.length ? (
        <EmptyState title={canPage ? "本页没有可编辑的研究项目" : "暂无可编辑的研究项目"}
          actionItems={canPage ? undefined : [{ href: "/research/projects/new", label: "新建研究项目" }]}>
          {canPage ? "可翻页查看更多项目。" : null}
        </EmptyState>
      ) : null}
      {editable.length ? (
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor={selectorId}>研究项目</FieldLabel>
            <Select value={selected} onValueChange={(value) => { setSelected(value); save.reset(); }} disabled={projects.isFetching || save.isPending}>
              <SelectTrigger id={selectorId} className="w-full"><SelectValue placeholder="选择项目" /></SelectTrigger>
              <SelectContent><SelectGroup>
                {editable.map((item) => <SelectItem value={item.id} key={item.id}>{item.title}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
      ) : null}
      {projects.data && canPage ? (
        <Pager label="研究项目" path={cursorPath} next={projects.data.next_cursor} disabled={projects.isFetching || save.isPending}
          onChange={(next) => { setSelected(""); save.reset(); setCursor(next); }} />
      ) : null}
      {save.isError ? <ApiErrorAlert error={save.error} /> : null}
      <DialogFooter>
        <Button type="submit" disabled={!project || projects.isFetching || save.isPending}>
          {save.isPending ? "正在保存" : "保存量化引用"}
        </Button>
      </DialogFooter>
    </form>
  );
}
