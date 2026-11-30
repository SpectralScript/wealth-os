"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { SelectField } from "@/components/ui/select-field";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { createRequestId } from "@/lib/api/core";
import {
  readTrainingAttempts, readTrainingOverview, startTrainingAttempt, type AttemptSummary, type TrainingAttempt,
  type TrainingOverview, type TrainingStage, type TrainingStart, type TrainingTrack,
} from "@/lib/api/research-training";
import { formatChinaDateTime } from "@/lib/time";

import { caseTypes, options, origins, outcomes, states, trainingAttributionLabel, trainingErrors, trainingStageLabel, type TrainingAccess } from "./training-labels";

const Attempt = dynamic(() => import("./training-attempt").then((module) => module.TrainingAttemptPanel),
  { loading: () => <LoadingState>正在打开训练案例</LoadingState> });
const ImportCases = dynamic(() => import("./training-evidence-forms").then((module) => module.ImportTrainingCases),
  { loading: () => <LoadingState>正在打开发现母集</LoadingState> });
const MilestoneForm = dynamic(() => import("./training-evidence-forms").then((module) => module.MilestoneForm),
  { loading: () => <LoadingState>正在打开训练记录</LoadingState> });

export function TrainingWorkspace({ project = "", attempt = "" }: { project?: string; attempt?: string }) {
  const { accessToken, status, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!user || !accessToken) return <LoginRequiredState>登录后可查看你的案例、训练成果及复盘。</LoginRequiredState>;
  const owner = `${user.id}:${[...user.roles].sort().join(",")}`;
  return <Workspace key={`${owner}:${project}:${attempt}`} initialAttempt={attempt} project={project} access={{
    token: accessToken, owner, canManage: user.roles.some((role) => role === "researcher" || role === "admin"),
  }} />;
}

function Workspace({ access, initialAttempt, project }: { access: TrainingAccess; initialAttempt: string; project: string }) {
  const client = useQueryClient();
  const [tab, setTab] = useState(project ? "library" : "route");
  const [selected, setSelected] = useState(initialAttempt);
  const [importing, setImporting] = useState(Boolean(project));
  const [milestone, setMilestone] = useState<{ track: TrainingTrack; stage: TrainingStage } | null>(null);
  const overview = useQuery({
    queryKey: ["training-overview", access.owner],
    queryFn: ({ signal }) => readTrainingOverview(access.token, signal),
    staleTime: 30000, retry: false,
  });
  const info = overview.data;
  function update(result?: TrainingAttempt) {
    if (result) client.setQueryData(["training-attempt", access.owner, result.id], result);
    void client.invalidateQueries({ queryKey: ["training-queue", access.owner] });
    void client.invalidateQueries({ queryKey: ["training-overview", access.owner] });
  }
  return <PageStack>
    <PageHeader title="研究训练" actionItems={[
      { href: "/research/daily", label: "日常研究", variant: "outline" },
      { href: "/research/projects", label: "持有研究来源", variant: "outline" },
    ]} />
    {overview.isPending && <LoadingState>正在读取路线和案例覆盖</LoadingState>}
    {overview.isError && <ApiErrorAlert error={overview.error} onRetry={() => void overview.refetch()} />}
    {info && <Tabs value={tab} onValueChange={setTab}>
      <TabsList aria-label="训练工作台视图" className="h-auto max-w-full flex-wrap justify-start">
        <TabsTrigger value="route">学习路线</TabsTrigger>
        <TabsTrigger value="practice">历史盲测</TabsTrigger>
        <TabsTrigger value="library">案例库与复盘</TabsTrigger>
      </TabsList>
      <TabsContent value="route">
        <Curriculum info={info} onRecord={setMilestone} />
      </TabsContent>
      <TabsContent value="practice" className="flex flex-col gap-4">
        <StartPractice info={info} access={access} onStart={(result) => { update(result); setSelected(result.id); }}
          openLibrary={() => setTab("library")} />
        <PracticeHistory info={info} access={access} onOpen={setSelected} />
      </TabsContent>
      <TabsContent value="library" className="flex flex-col gap-4">
        <Coverage info={info} onImport={() => setImporting(true)} />
        <PracticeHistory info={info} access={access} onOpen={setSelected} archive />
        <ErrorReview info={info} />
      </TabsContent>
    </Tabs>}
    <Dialog open={Boolean(selected)} onOpenChange={(open) => { if (!open) setSelected(""); }}>
      <DialogContent size="wide">
        <DialogHeader><DialogTitle>历史盲测</DialogTitle>
          <DialogDescription>锁定当时判断后，可单独查看后续行情和回放结果。</DialogDescription></DialogHeader>
        {selected && info && <Attempt key={selected} id={selected} info={info} access={access} onChanged={update} />}
      </DialogContent>
    </Dialog>
    <Dialog open={importing && Boolean(info?.can_manage)} onOpenChange={setImporting}>
      <DialogContent size="form">
        <DialogHeader><DialogTitle>导入历史案例</DialogTitle>
          <DialogDescription>从冻结持有研究中导入完整候选母集。</DialogDescription></DialogHeader>
        {importing && info?.can_manage && <ImportCases access={access} project={project} onSaved={() => update()} />}
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(milestone)} onOpenChange={(open) => { if (!open) setMilestone(null); }}>
      <DialogContent size="form">
        <DialogHeader><DialogTitle>记录训练成果</DialogTitle>
          {milestone && <DialogDescription>{milestone.track.title} · {milestone.stage.title}</DialogDescription>}</DialogHeader>
        {milestone && info && <MilestoneForm access={access} info={info} {...milestone} onSaved={() => {
          update();
          setMilestone(null);
        }} />}
      </DialogContent>
    </Dialog>
  </PageStack>;
}

function Curriculum({ info, onRecord }: {
  info: TrainingOverview; onRecord: (value: { track: TrainingTrack; stage: TrainingStage }) => void;
}) {
  const [selected, setSelected] = useState<TrainingTrack["code"]>("foundations");
  const track = info.tracks.find((item) => item.code === selected) ?? info.tracks[0];
  if (!track) return null;
  const completed = info.milestones.filter((item) => item.track === track.code);
  const recorded = new Map(completed.map((item) => [item.stage, item]));
  const next = track.stages.find((code) => !recorded.has(code));
  const sides = new Map(info.tracks.map((item) => [item.code, item]));
  return <WorkspaceSplit sidebar="left">
    <Card>
      <CardHeader><CardTitle asChild><h2>研究方向</h2></CardTitle><CardDescription>按能力依赖安排练习。基本面研究可与核心量化方向并行。</CardDescription></CardHeader>
      <CardContent>
        <div className="flex flex-col items-stretch gap-1" aria-label="选择训练方向">
          {info.tracks.map((item) => <Button key={item.code} type="button" variant={item.code === track.code ? "secondary" : "ghost"}
            aria-pressed={item.code === track.code} className="h-auto justify-between gap-3 whitespace-normal text-left"
            onClick={() => setSelected(item.code)}>
            <span>{/^[A-F]$/.test(item.code) ? `${strategyDisplayCode(item.code)} · ` : ""}{item.title}</span>
            <span className="tabular-nums text-muted-foreground">{info.milestones.filter((record) => record.track === item.code).length}/{item.stages.length}</span>
          </Button>)}
        </div>
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle asChild><h2>{track.title}</h2></CardTitle>
        <CardDescription>{track.goal}</CardDescription></CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm">{track.topics}</p>
        {!!track.prior?.length && <p className="text-sm text-muted-foreground">建议先学习 {track.prior.map((code) => sides.get(code)?.title).join("、")}</p>}
        <ol className="divide-y" aria-label="方向训练阶段">
          {track.stages.map((code) => {
            const stage = info.stages.find((item) => item.code === code);
            const entry = recorded.get(code);
            if (!stage) return null;
            return <li key={code} className="flex flex-col gap-2 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-medium">{trainingStageLabel(code, stage.title)}</h3>
                {entry ? <Badge variant="secondary">已记录</Badge> : info.can_manage && code === next &&
                  <Button size="sm" type="button" variant="outline" onClick={() => onRecord({ track, stage })}>记录成果</Button>}
              </div>
              <p className="text-sm">{stage.task}</p><p className="text-sm text-muted-foreground">{stage.criterion}</p>
              {entry && <details className="text-sm">
                <summary className="cursor-pointer">查看 {formatChinaDateTime(entry.completed_at)} 的记录</summary>
                <p className="mt-2 whitespace-pre-wrap break-words">{entry.submission}</p>
                <p className="mt-1 whitespace-pre-wrap break-words text-muted-foreground">{entry.self_review}</p>
                {entry.study && <Link className="mt-1 inline-block underline underline-offset-4"
                  href={`/research/projects/${entry.study.project_id}#holding-studies`}>关联持有研究</Link>}
                {!!entry.attempts?.length && <div className="mt-1 flex flex-wrap gap-3">{entry.attempts.map((item, index) =>
                  <Link key={item} className="underline underline-offset-4" href={`/research/training?attempt=${item}`}>案例 {index + 1}</Link>)}</div>}
              </details>}
            </li>;
          })}
        </ol>
      </CardContent>
    </Card>
  </WorkspaceSplit>;
}

function StartPractice({ info, access, onStart, openLibrary }: {
  info: TrainingOverview; access: TrainingAccess; onStart: (result: TrainingAttempt) => void; openLibrary: () => void;
}) {
  const [strategy, setStrategy] = useState<NonNullable<TrainingStart["strategy"]> | "mixed">("mixed");
  const [origin, setOrigin] = useState<TrainingStart["origin"]>("historical");
  const [key, setKey] = useState(createRequestId);
  const eligible = strategy === "mixed" ? info.coverage : info.coverage.filter((item) => item.strategy === strategy);
  const hasDemo = eligible.some((item) => item.demo_available > 0);
  const start = useMutation({
    mutationFn: () => startTrainingAttempt(access.token, { strategy: strategy === "mixed" ? null : strategy, origin }, key),
    onSuccess: (result) => { setKey(createRequestId()); onStart(result); },
  });
  const available = origin === "demo" ? hasDemo : eligible.some((item) => item.remaining > 0);
  return <Card>
    <CardHeader><CardTitle asChild><h2>开始一次盲测</h2></CardTitle>
      <CardDescription>案例从完整母集中抽取。先用可见资料作答，再解封后续结果。</CardDescription></CardHeader>
    <CardContent className="flex flex-col gap-3">
      <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => { event.preventDefault(); if (available && !start.isPending) start.mutate(); }}>
        <div className="min-w-0 flex-1 basis-52">
          <SelectField placeholder="请选择" label="训练子策略" value={strategy} options={[{ value: "mixed", label: "跨策略盲测" }, ...info.definitions.map((row) => ({ value: row.code, label: strategyLabel(row.code, row.title) }))]}
            onChange={(value) => { setStrategy(value as typeof strategy); setKey(createRequestId()); start.reset(); }} disabled={start.isPending} />
        </div>
        <div className="min-w-0 flex-1 basis-36">
          <SelectField placeholder="请选择" label="样本类型" value={origin} options={options(origins)}
            onChange={(value) => { setOrigin(value as TrainingStart["origin"]); setKey(createRequestId()); start.reset(); }} disabled={start.isPending} />
        </div>
        {info.can_manage && <Button type="submit" disabled={start.isPending || !available}>{start.isPending ? "正在抽取" : "抽取案例"}</Button>}
      </form>
      {start.isError && <ApiErrorAlert error={start.error} />}
      {!available && <EmptyState title={origin === "demo" ? "该子策略的合成练习已抽完" : "该子策略暂无可抽取的历史案例"} action={
        origin === "historical" && hasDemo
          ? <Button type="button" variant="outline" onClick={() => { setOrigin("demo"); setKey(createRequestId()); }}>选择合成练习</Button>
          : <Button type="button" variant="outline" onClick={openLibrary}>查看案例覆盖</Button>
      } />}
    </CardContent>
  </Card>;
}

function PracticeHistory({ info, access, archive = false, onOpen }: {
  info: TrainingOverview; access: TrainingAccess; archive?: boolean; onOpen: (id: string) => void;
}) {
  const [strategy, setStrategy] = useState("all");
  const [state, setState] = useState("all");
  const [caseType, setCaseType] = useState("all");
  const [errorCode, setErrorCode] = useState("all");
  const [cursor, setCursor] = useState("");
  const select = (set: (value: string) => void) => (value: string) => { set(value); setCursor(""); };
  const records = useQuery({
    queryKey: ["training-queue", access.owner, strategy, archive, state, caseType, errorCode, cursor],
    queryFn: ({ signal }) => readTrainingAttempts(access.token, {
      strategy: strategy === "all" ? "" : strategy,
      state: archive ? "reviewed" : state === "all" ? "" : state,
      case_type: caseType === "all" ? "" : caseType, error_code: errorCode === "all" ? "" : errorCode, cursor,
    }, signal),
    retry: false,
  });
  return <Card>
    <CardHeader><CardTitle asChild><h2>{archive ? "已复盘案例" : "练习记录"}</h2></CardTitle></CardHeader>
    <CardContent className="flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <SelectField placeholder="请选择" label="按策略筛选" value={strategy} onChange={select(setStrategy)}
          options={[{ value: "all", label: "全部策略" }, ...info.definitions.map((row) => ({ value: row.code, label: strategyLabel(row.code, row.title) }))]} />
        {archive
          ? <SelectField placeholder="请选择" label="按案例类型筛选" value={caseType} onChange={select(setCaseType)}
            options={[{ value: "all", label: "全部案例类型" }, ...options(caseTypes)]} />
          : <SelectField placeholder="请选择" label="按进度筛选" value={state} onChange={select(setState)}
            options={[{ value: "all", label: "全部进度" }, ...options(states)]} />}
        {archive && <SelectField placeholder="请选择" label="按归因代码筛选" value={errorCode} onChange={select(setErrorCode)}
          options={[{ value: "all", label: "全部归因代码" }, ...(Object.keys(trainingErrors) as (keyof typeof trainingErrors)[]).map((value) => ({ value, label: trainingAttributionLabel(value) }))]} />}
      </div>
      {records.isPending && <LoadingState>正在读取练习记录</LoadingState>}
      {records.isError && <ApiErrorAlert error={records.error} onRetry={() => void records.refetch()} />}
      {records.data?.items.length === 0 && <EmptyState title={archive ? "暂无符合筛选的复盘" : "暂无符合筛选的练习"} />}
      {!!records.data?.items.length && <Table aria-label={archive ? "已复盘案例" : "练习记录"}>
        <TableHeader><TableRow><TableHead>训练记录</TableHead><TableHead>样本</TableHead><TableHead>进度</TableHead>
          {archive && <TableHead>案例类型</TableHead>}<TableHead>冻结结果</TableHead>
        </TableRow></TableHeader>
        <TableBody>{records.data.items.map((item: AttemptSummary) => <TableRow key={item.id}>
          <TableCell><Button type="button" variant="link" className="h-auto p-0" onClick={() => onOpen(item.id)}>
            {item.strategy ? strategyLabel(item.strategy) : "跨策略"} · {formatChinaDateTime(item.started_at)}
          </Button></TableCell>
          <TableCell>{origins[item.origin]}</TableCell>
          <TableCell>{states[item.state]}</TableCell>
          {archive && <TableCell>{item.case_type ? caseTypes[item.case_type] : "—"}</TableCell>}
          <TableCell>{item.outcome ? outcomes[item.outcome] : "未揭晓"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>}
      {records.data && (cursor || records.data.next_cursor) && <Pager cursor={cursor} next={records.data.next_cursor ?? null}
        onChange={setCursor} disabled={records.isFetching} />}
    </CardContent>
  </Card>;
}

function Coverage({ info, onImport }: { info: TrainingOverview; onImport: () => void }) {
  return <Card>
    <CardHeader>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle asChild><h2>历史案例覆盖</h2></CardTitle>
        {info.can_manage && <Button type="button" variant="outline" size="sm" onClick={onImport}>导入冻结母集</Button>}
      </div>
      <CardDescription>每个子策略的初期训练目标为 {info.case_target} 个历史案例。策略认证使用独立实证标准。</CardDescription>
    </CardHeader>
    <CardContent><Table aria-label="按子策略查看案例覆盖">
      <TableHeader><TableRow><TableHead>子策略</TableHead><TableHead>已入库</TableHead><TableHead>已复盘</TableHead></TableRow></TableHeader>
      <TableBody>{info.coverage.map((item) => <TableRow key={item.strategy}>
        <TableCell>{strategyLabel(item.strategy, info.definitions.find((row) => row.code === item.strategy)?.title)}</TableCell>
        <TableCell className="tabular-nums">{item.historical} / {info.case_target}</TableCell>
        <TableCell className="tabular-nums">{item.practiced}</TableCell>
      </TableRow>)}</TableBody>
    </Table></CardContent>
  </Card>;
}

function ErrorReview({ info }: { info: TrainingOverview }) {
  return <Card>
    <CardHeader><CardTitle asChild><h2>过程归因</h2></CardTitle>
      <CardDescription>正常概率性亏损 {info.normal_losses} 次，单独记录。一次案例可涉及多项操作或研究问题。</CardDescription></CardHeader>
    <CardContent>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        {(Object.keys(trainingErrors) as (keyof typeof trainingErrors)[]).filter((code) => code !== "ERR14").map((code) =>
          <div key={code} className="flex items-center justify-between gap-3 border-b py-1">
            <dt>{trainingAttributionLabel(code)}</dt><dd className="tabular-nums">{info.errors[code as keyof typeof info.errors] ?? 0}</dd>
          </div>)}
      </dl>
    </CardContent>
  </Card>;
}
