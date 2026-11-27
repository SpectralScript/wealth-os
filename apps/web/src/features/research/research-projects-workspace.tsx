"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { createRequestId } from "@/lib/api/core";
import { createResearchProject, fetchResearchProject, fetchResearchProjects } from "@/lib/api/research-projects";

import { ResearchEvidence } from "./research-evidence";
import { ResearchHypotheses } from "./research-hypotheses";
import { ResearchReferences } from "./research-references";
import { ResearchConclusions, ResearchEvents } from "./research-synthesis";

const projectLists = {
  events: { title: "人工事件候选", description: "从项目查看登记的事件及人工复核记录。", action: "查看事件", fragment: "#events" },
  list: { title: "研究项目", description: undefined, action: "查看项目", fragment: "" },
  materials: { title: "材料引用", description: "外部材料和固定量化结果按项目保存。", action: "查看引用", fragment: "#references" },
  evidence: { title: "研究证据", description: "从项目查看支持或反对研究判断的证据。", action: "查看证据", fragment: "#evidence" },
  hypotheses: { title: "研究假设", description: "从项目核对假设的检验期限、证伪条件和历史版本。", action: "查看假设", fragment: "#hypotheses" },
};
type ListMode = keyof typeof projectLists;
type Access = { token: string; owner: string; canManage: boolean };
const createLink = { href: "/research/projects/new", label: "新建研究项目" };
const backLink = { href: "/research/projects", label: "返回研究项目", variant: "outline" as const };
const projectListKey = (owner: string) => ["research-projects", owner];

export function ResearchProjectsWorkspace({ mode, projectId, evidenceId, hypothesisId, conclusionId, eventId }: {
  mode: ListMode | "create" | "detail"; projectId?: string; evidenceId?: string; hypothesisId?: string; conclusionId?: string; eventId?: string;
}) {
  const { accessToken, status, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!accessToken || !user) return <LoginRequiredState>登录后查看本人研究项目。</LoginRequiredState>;
  const owner = `${user.id}:${[...user.roles].sort().join(",")}`;
  const access = {
    token: accessToken, owner, canManage: user.roles.some((role) => role === "admin" || role === "researcher"),
  };
  if (mode === "create") return <ProjectForm key={owner} access={access} />;
  if (mode === "detail" && projectId) return <ProjectDetail key={`${owner}:${projectId}`} access={access} id={projectId} evidenceId={evidenceId} hypothesisId={hypothesisId} conclusionId={conclusionId} eventId={eventId} />;
  return <ProjectList key={`${owner}:${mode}`} access={access} mode={mode === "detail" ? "list" : mode} />;
}

function ProjectList({ access, mode }: { access: Access; mode: ListMode }) {
  const presentation = projectLists[mode];
  const [cursor, setCursor] = useState("");
  const query = useQuery({
    queryKey: [...projectListKey(access.owner), cursor],
    queryFn: ({ signal }) => fetchResearchProjects(access.token, cursor, signal),
    retry: false,
  });
  const page = query.data;
  return (
    <PageStack>
      <PageIntroCard
        title={presentation.title}
        description={presentation.description}
        actionItems={access.canManage ? [mode === "list" ? createLink : { ...createLink, variant: "outline" }] : undefined}
      />
      {query.isPending ? <LoadingState>正在读取研究项目</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {page && !page.items.length ? (
        <EmptyState title="暂无研究项目">
          {access.canManage ? "创建项目后，可在同一处整理材料、研究证据和结论。" : "当前账号只可查看自己的项目。"}
        </EmptyState>
      ) : null}
      {page?.items.length ? (
        <Card>
          <CardContent className="divide-y px-4">
            {page.items.map((project) => (
              <article key={project.id} className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="min-w-0 grow basis-72">
                  <h2 className="break-words font-semibold">{project.title}</h2>
                  <p className="break-words text-sm text-muted-foreground">{project.focus} · {project.question}</p>
                </div>
                <Button asChild variant="outline" size="sm">
                  <Link href={`/research/projects/${project.id}${presentation.fragment}`}>{presentation.action}</Link>
                </Button>
              </article>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {page && (cursor || page.next_cursor) ? <Pager cursor={cursor} next={page.next_cursor} onChange={setCursor} disabled={query.isFetching} /> : null}
    </PageStack>
  );
}

function ProjectForm({ access }: { access: Access }) {
  const router = useRouter();
  const client = useQueryClient();
  const [key] = useState(createRequestId);
  const command = useMutation({
    mutationFn: (form: FormData) => createResearchProject(access.token, {
      title: String(form.get("title") ?? "").trim(),
      focus: String(form.get("focus") ?? "").trim(),
      question: String(form.get("question") ?? "").trim(),
      scope: String(form.get("scope") ?? "").trim(),
    }, key),
    onSuccess: (project) => {
      void client.invalidateQueries({ queryKey: projectListKey(access.owner) });
      router.push(`/research/projects/${project.id}`);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    command.mutate(new FormData(event.currentTarget));
  }

  return (
    <PageStack>
      <PageIntroCard title="新建研究项目" actionItems={[backLink]} />
      {access.canManage ? (
        <Card className="max-w-3xl">
          <CardContent className="pt-6">
            <form onSubmit={submit} className="flex flex-col gap-4">
              <FieldGroup>
                <Field><FieldLabel htmlFor="project-title">项目名称</FieldLabel>
                  <Input id="project-title" name="title" required maxLength={160} disabled={command.isPending} /></Field>
                <Field><FieldLabel htmlFor="project-focus">关注对象</FieldLabel>
                  <Input id="project-focus" name="focus" required maxLength={160} disabled={command.isPending} /></Field>
                <Field><FieldLabel htmlFor="project-question">研究问题</FieldLabel>
                  <Textarea aria-describedby="project-question-example" id="project-question" name="question" required maxLength={1000} disabled={command.isPending} />
                  <FieldDescription id="project-question-example">例如，过去三年的现金分红是否由经营现金流覆盖？</FieldDescription>
                </Field>
                <Field><FieldLabel htmlFor="project-scope">研究范围（可选）</FieldLabel>
                  <Textarea id="project-scope" name="scope" maxLength={1000} disabled={command.isPending} /></Field>
              </FieldGroup>
              {command.isError ? <ApiErrorAlert error={command.error} /> : null}
              <Button type="submit" className="w-fit" disabled={command.isPending}>
                {command.isPending ? "正在保存" : "创建项目"}
              </Button>
            </form>
          </CardContent>
        </Card>
      ) : <EmptyState title="当前账号只能查看研究项目">返回列表可回读已保存的项目。</EmptyState>}
    </PageStack>
  );
}

function ProjectDetail({ access, id, evidenceId, hypothesisId, conclusionId, eventId }: {
  access: Access; id: string; evidenceId?: string; hypothesisId?: string; conclusionId?: string; eventId?: string;
}) {
  const query = useQuery({
    queryKey: ["research-project", access.owner, id],
    queryFn: ({ signal }) => fetchResearchProject(access.token, id, signal),
    retry: false,
  });
  const project = query.isError ? undefined : query.data;
  const judgments = { id, token: access.token, owner: access.owner, canManage: Boolean(project?.can_manage) };
  return (
    <PageStack>
      <PageIntroCard
        title={project?.title ?? "研究项目"}
        description={project ? `${project.focus} · ${project.question}` : undefined}
        actionItems={project ? [backLink, { href: "#conclusions", label: "研究结论", variant: "outline" }, { href: "#events", label: "人工事件候选", variant: "outline" }] : [backLink]}
      />
      {query.isPending ? <LoadingState>正在读取研究项目</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {project?.scope ? <p className="break-words text-sm text-muted-foreground">研究范围 · {project.scope}</p> : null}
      {project ? <>
        <ResearchReferences {...judgments} />
        <ResearchEvidence key={evidenceId ?? "evidence"} access={judgments} focused={evidenceId} />
        <ResearchHypotheses key={hypothesisId ?? "hypotheses"} access={judgments} focused={hypothesisId} />
        <ResearchConclusions key={conclusionId ?? "conclusions"} access={judgments} focused={conclusionId} />
        <ResearchEvents key={eventId ?? "events"} access={judgments} focused={eventId} />
      </> : null}
    </PageStack>
  );
}
