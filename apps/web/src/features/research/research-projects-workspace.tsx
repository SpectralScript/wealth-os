"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageSectionLinks } from "@/components/layout/page-section-links";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { boardPath } from "@/features/strategies/strategy-board-config";
import { factorValidationLink } from "@/features/strategies/strategy-workflow-links";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { createRequestId } from "@/lib/api/core";
import { createResearchProject, fetchResearchProject, fetchResearchProjects, type ResearchProjectInput } from "@/lib/api/research-projects";
import { readStrategyWatch, strategyWatchKey, type StrategyWatchTarget } from "@/lib/api/strategy-watch";

import { ResearchEvidence, type JudgmentAccess } from "./research-evidence";
import { AdvantageWorkbench } from "./advantage-workbench";
import { ResearchHypotheses } from "./research-hypotheses";
import { ResearchReferences } from "./research-references";
import { ResearchConclusions, ResearchEvents } from "./research-synthesis";

const projectLists = {
  events: { title: "研究事件", description: "从项目查看登记的事件及人工复核记录。", action: "查看事件", fragment: "#events" },
  list: { title: "研究项目", description: "按项目整理材料、证据、假设和事件。", action: "查看项目", fragment: "" },
  materials: { title: "研究材料", description: "外部材料和固定量化结果按项目保存。", action: "查看引用", fragment: "#references" },
  evidence: { title: "研究证据", description: "从项目查看支持或反对研究判断的证据。", action: "查看证据", fragment: "#evidence" },
  hypotheses: { title: "研究假设", description: "查看各项目的检验期限、证伪条件和假设版本。", action: "查看假设", fragment: "#hypotheses" },
};
type ListMode = keyof typeof projectLists;
type Access = { token: string; owner: string; canManage: boolean };
type ProjectOrigin = NonNullable<ResearchProjectInput["strategy_origin"]>;
const projectViews = [
  { mode: "list", href: "/research/projects", label: "项目列表" },
  { mode: "materials", href: "/research/materials", label: "材料" },
  { mode: "evidence", href: "/research/evidence", label: "证据" },
  { mode: "hypotheses", href: "/research/hypotheses", label: "假设" },
  { mode: "events", href: "/research/events", label: "事件" },
] as const;
const projectSections = [
  { href: "#references", label: "材料引用" },
  { href: "#evidence", label: "证据" },
  { href: "#hypotheses", label: "假设" },
  { href: "#events", label: "事件候选" },
  { href: "#advantage-studies", label: "交易优势" },
  { href: "#fusion-studies", label: "量化与主观融合" },
  { href: "#holding-studies", label: "持有与退出" },
  { href: "#conclusions", label: "研究结论" },
] as const;
const createLink = { href: "/research/projects/new", label: "新建研究项目" };
const backLink = { href: "/research/projects", label: "返回研究项目", variant: "outline" as const };
const dailyLink = { href: "/research/daily", label: "日常研究", variant: "outline" as const };
const projectListKey = (owner: string) => ["research-projects", owner];

const FusionWorkspace = dynamic(() => import("./fusion-workbench").then((module) => module.FusionWorkspace), {
  loading: () => <LoadingState>正在打开融合研究</LoadingState>,
});
const HoldingWorkspace = dynamic(() => import("./holding-workbench").then((module) => module.HoldingWorkspace), {
  loading: () => <LoadingState>正在打开持有研究</LoadingState>,
});

const deferredStudies = {
  fusion: { id: "fusion-studies", title: "量化与主观融合", Workspace: FusionWorkspace },
  holding: { id: "holding-studies", title: "右侧确认与多周期持有", Workspace: HoldingWorkspace },
};

function DeferredResearchPanel({ access, kind }: { access: JudgmentAccess; kind: keyof typeof deferredStudies }) {
  const [opened, setOpened] = useState(false);
  const { id, title, Workspace } = deferredStudies[kind];
  return <Card id={id} className="scroll-mt-24">
    <CardHeader><div className="flex flex-wrap items-center justify-between gap-2">
      <CardTitle asChild><h2>{title}</h2></CardTitle>
      <Button type="button" variant="outline" aria-expanded={opened} onClick={() => setOpened((value) => !value)}>
        {opened ? "收起研究" : "打开研究"}
      </Button>
    </div></CardHeader>
    {kind === "fusion" && !opened ? <CardContent className="text-sm text-muted-foreground">
      先记录当时可见的量化信号和人工判断，再用历史盲测或前向跟踪比较纯量化、量化加人工筛选和独立主观判断。
    </CardContent> : null}
    {opened ? <CardContent><Workspace access={access} /></CardContent> : null}
  </Card>;
}

export function ResearchProjectsWorkspace({ mode, projectId, evidenceId, hypothesisId, conclusionId, eventId, origin }: {
  mode: ListMode | "create" | "detail"; projectId?: string; evidenceId?: string; hypothesisId?: string; conclusionId?: string; eventId?: string;
  origin?: ProjectOrigin;
}) {
  const { accessToken, status, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!accessToken || !user) return <LoginRequiredState>登录后查看本人研究项目。</LoginRequiredState>;
  const owner = `${user.id}:${[...user.roles].sort().join(",")}`;
  const access = {
    token: accessToken, owner, canManage: user.roles.some((role) => role === "admin" || role === "researcher"),
  };
  if (mode === "create") return origin
    ? <WatchProjectForm key={`${owner}:${origin.strategy}:${origin.instrument_id}`} access={access} origin={origin} />
    : <ProjectForm key={owner} access={access} />;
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
      <PageHeader
        title={presentation.title}
        description={presentation.description}
        actionItems={[...(access.canManage ? [mode === "list" ? createLink : { ...createLink, variant: "outline" as const }] : []), dailyLink]}
      />
      <PageSectionLinks variant="tabs" label="研究项目视图" items={projectViews}
        activeHref={projectViews.find((view) => view.mode === mode)?.href} />
      {query.isPending ? <LoadingState>正在读取研究项目</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {page && !page.items.length ? (
        <EmptyState title="暂无研究项目">
          {access.canManage ? "创建项目后，可在同一处整理材料、研究证据和结论。" : "当前账号只可查看自己的项目。"}
        </EmptyState>
      ) : null}
      {page?.items.length ? (
        <Card>
          <CardContent className="divide-y px-4 py-1 sm:px-5">
            {page.items.map((project) => (
              <article key={project.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-4 sm:gap-5">
                <div className="grid min-w-0 gap-1">
                  <h2 className="break-words font-semibold">{project.title}</h2>
                  <p className="break-words text-sm leading-snug text-muted-foreground">{project.focus} · {project.question}</p>
                  {project.strategy_origin ? <p className="mt-1 text-sm text-muted-foreground">{strategyLabel(project.strategy_origin.strategy)}</p> : null}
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

function WatchProjectForm({ access, origin }: { access: Access; origin: ProjectOrigin }) {
  const watch = useQuery({
    queryKey: strategyWatchKey(access.owner, origin.strategy),
    queryFn: ({ signal }) => readStrategyWatch(access.token, origin.strategy, signal),
  });
  if (watch.isPending) return <LoadingState>正在核对策略和跟踪标的</LoadingState>;
  if (watch.isError) return <ApiErrorAlert error={watch.error} onRetry={() => void watch.refetch()} />;
  const target = watch.data.targets.find((row) => row.instrument_id === origin.instrument_id);
  if (!target) return <PageStack><EmptyState title="该标的已移出策略看板"
    action={<Button asChild variant="outline"><Link href={boardPath(origin.strategy)}>返回策略看板</Link></Button>} /></PageStack>;
  return <ProjectForm access={access} watch={{ origin, target }} />;
}

function ProjectForm({ access, watch }: {
  access: Access; watch?: { origin: ProjectOrigin; target: StrategyWatchTarget };
}) {
  const router = useRouter();
  const client = useQueryClient();
  const [key] = useState(createRequestId);
  const command = useMutation({
    mutationFn: (form: FormData) => createResearchProject(access.token, {
      title: String(form.get("title") ?? "").trim(),
      focus: String(form.get("focus") ?? "").trim(),
      question: String(form.get("question") ?? "").trim(),
      scope: String(form.get("scope") ?? "").trim(),
      ...(watch ? { strategy_origin: watch.origin } : {}),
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
      <PageHeader title="新建研究项目"
        description={watch ? strategyLabel(watch.origin.strategy) : undefined}
        actionItems={[watch ? { ...backLink, href: boardPath(watch.origin.strategy), label: "返回策略看板" } : backLink]} />
      {access.canManage ? (
        <Card className="max-w-3xl">
          <CardContent className="pt-6">
            <form onSubmit={submit} className="flex flex-col gap-4">
              <FieldGroup>
                <Field><FieldLabel htmlFor="project-title">项目名称</FieldLabel>
                  <Input id="project-title" name="title" required maxLength={160} disabled={command.isPending}
                    defaultValue={watch ? `${strategyLabel(watch.origin.strategy)} · ${watch.target.name}`.slice(0, 160) : undefined} /></Field>
                <Field><FieldLabel htmlFor="project-focus">关注对象</FieldLabel>
                  <Input id="project-focus" name="focus" required maxLength={160} disabled={command.isPending}
                    defaultValue={watch ? `${watch.target.name}（${watch.target.quote_symbol ?? watch.target.symbol}）`.slice(0, 160) : undefined} /></Field>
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
      ) : <EmptyState title="当前账号只有查看权限">可返回项目列表查看已保存的研究。</EmptyState>}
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
      <PageHeader
        title={project?.title ?? "研究项目"}
        description={project
          ? [project.strategy_origin ? strategyLabel(project.strategy_origin.strategy) : null, project.focus, project.question].filter(Boolean).join(" · ")
          : undefined}
        actionItems={project ? [
          backLink, { ...dailyLink, href: `/research/daily?project=${project.id}`, label: "本项目研究机会" }, factorValidationLink,
          ...(project.strategy_origin ? [{
            href: boardPath(project.strategy_origin.strategy), label: "来源策略看板", variant: "outline" as const,
          }] : []),
        ] : [backLink]}
      />
      {query.isPending ? <LoadingState>正在读取研究项目</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {project?.scope ? <p className="break-words text-sm text-muted-foreground">研究范围 · {project.scope}</p> : null}
      {project ? <>
        <PageSectionLinks label="项目内导航" items={projectSections} />
        <ResearchReferences {...judgments} />
        <ResearchEvidence key={evidenceId ?? "evidence"} access={judgments} focused={evidenceId} />
        <ResearchHypotheses key={hypothesisId ?? "hypotheses"} access={judgments} focused={hypothesisId}
          initialStrategy={project.strategy_origin?.strategy} />
        <ResearchEvents key={eventId ?? "events"} access={judgments} focused={eventId} />
        <AdvantageWorkbench access={judgments} />
        <DeferredResearchPanel access={judgments} kind="fusion" />
        <DeferredResearchPanel access={judgments} kind="holding" />
        <ResearchConclusions key={conclusionId ?? "conclusions"} access={judgments} focused={conclusionId} />
      </> : null}
    </PageStack>
  );
}
